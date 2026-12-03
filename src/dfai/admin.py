"""Administrative routes for managing dfai users."""

import os
from pathlib import Path
from urllib.parse import urlparse

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_user
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from dfai.config import (
    ADMIN_SETTINGS_KEYS,
    PROJECT_ROOT,
    get_runtime_config_dir,
    make_llm_client,
    save_admin_settings,
)
from dfai.decorators import admin_required
from dfai.extensions import db
from dfai.models import User

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")
VALID_ROLES = {"admin", "user"}
MINIMUM_PASSWORD_LENGTH = 12


def _get_user_or_404(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    return user


def _active_admin_count():
    return db.session.scalar(
        select(func.count(User.id)).where(
            User.role == "admin",
            User.is_active.is_(True),
        )
    )


def _cannot_remove_last_active_admin(user):
    return user.role == "admin" and user.is_active and _active_admin_count() <= 1


@admin_bp.route("/users", methods=["GET"])
@admin_required
def users():
    all_users = db.session.scalars(
        select(User).order_by(func.lower(User.username), User.id)
    ).all()
    return render_template("admin/users.html", users=all_users)


@admin_bp.route("/settings", methods=["GET", "POST"])
@admin_required
def settings():
    current_settings = current_app.extensions["dfai_settings"]

    if request.method == "POST":
        values = {
            key: (request.form.get(key) or "").strip() for key in ADMIN_SETTINGS_KEYS
        }
        provider = values["INFERENCE_PROVIDER"].lower()
        if provider not in {"canned", "ollama", "oci"}:
            abort(400, description="Unsupported inference provider.")
        values["INFERENCE_PROVIDER"] = provider

        try:
            timeout = int(values["OLLAMA_TIMEOUT"] or "300")
            if timeout < 1 or timeout > 3600:
                raise ValueError
        except ValueError:
            flash("Ollama timeout must be between 1 and 3600 seconds.", "error")
            return render_template("admin/settings.html", settings=current_settings)

        values["OLLAMA_TIMEOUT"] = str(timeout)
        if provider == "ollama":
            parsed_url = urlparse(values["OLLAMA_BASE_URL"])
            if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
                flash("Enter a valid HTTP or HTTPS Ollama base URL.", "error")
                return render_template("admin/settings.html", settings=values)
            if not values["OLLAMA_MODEL"]:
                flash("An Ollama model name is required.", "error")
                return render_template("admin/settings.html", settings=values)

        if provider == "oci":
            required = ("compartment_id", "endpoint", "config_ai", "model_id")
            if any(not values[key] for key in required):
                flash(
                    "OCI requires a config file, compartment, endpoint and model ID.",
                    "error",
                )
                return render_template("admin/settings.html", settings=values)
            config_path = Path(values["config_ai"]).expanduser()
            if not config_path.is_absolute():
                candidates = [
                    PROJECT_ROOT / config_path,
                    get_runtime_config_dir(current_settings) / config_path,
                ]
                config_path = next(
                    (path for path in candidates if path.is_file()), candidates[0]
                )
            if not config_path.is_file():
                flash("The configured OCI SDK config file does not exist.", "error")
                return render_template("admin/settings.html", settings=values)
            endpoint = urlparse(values["endpoint"])
            if endpoint.scheme != "https" or not endpoint.netloc:
                flash("The OCI endpoint must be a valid HTTPS URL.", "error")
                return render_template("admin/settings.html", settings=values)

        if values["CANNED_RESPONSE_FILE"]:
            response_path = Path(values["CANNED_RESPONSE_FILE"]).expanduser()
            if not response_path.is_absolute():
                candidates = [
                    PROJECT_ROOT / response_path,
                    get_runtime_config_dir(current_settings) / response_path,
                ]
                response_path = next(
                    (path for path in candidates if path.is_file()), candidates[0]
                )
            if not response_path.is_file():
                flash("The configured canned response file does not exist.", "error")
                return render_template("admin/settings.html", settings=values)

        try:
            candidate_settings = dict(current_settings)
            candidate_settings.update(values)
            # Process environment variables are authoritative even when an
            # administrator edits the persisted user configuration.
            environment_keys = (
                *candidate_settings,
                "SECRET_KEY",
                "SQLALCHEMY_DATABASE_URI",
            )
            for key in environment_keys:
                if key in os.environ:
                    candidate_settings[key] = os.environ[key]
            candidate_client = make_llm_client(candidate_settings)
            updated_settings = save_admin_settings(values, current_settings)
            current_app.extensions["dfai_settings"] = updated_settings
            current_app.extensions["dfai_llm_client"] = candidate_client
        except Exception as exc:
            current_app.logger.exception("Unable to apply application configuration")
            flash(f"Unable to save application configuration: {exc}", "error")
            return render_template("admin/settings.html", settings=values)

        flash("Application configuration saved.", "success")
        return redirect(url_for("admin.settings"))

    return render_template("admin/settings.html", settings=current_settings)


@admin_bp.route("/users/new", methods=["POST"])
@admin_required
def create_user():
    username = (request.form.get("username") or "").strip().lower()
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""
    role = (request.form.get("role") or "user").strip().lower()

    if not username or not email:
        flash("Username and email are required.", "error")
        return redirect(url_for("admin.users"))

    if len(username) > 80 or len(email) > 254:
        flash("Username or email exceeds the permitted length.", "error")
        return redirect(url_for("admin.users"))

    if role not in VALID_ROLES:
        abort(400, description="Invalid role.")

    if len(password) < MINIMUM_PASSWORD_LENGTH:
        flash(
            f"Password must contain at least {MINIMUM_PASSWORD_LENGTH} characters.",
            "error",
        )
        return redirect(url_for("admin.users"))

    existing_username = db.session.scalar(
        select(User.id).where(func.lower(User.username) == username)
    )
    existing_email = db.session.scalar(
        select(User.id).where(func.lower(User.email) == email)
    )

    if existing_username is not None or existing_email is not None:
        flash("Username or email is already in use.", "error")
        return redirect(url_for("admin.users"))

    user = User(
        username=username,
        email=email,
        password_hash=generate_password_hash(password),
        role=role,
        is_active=True,
        must_change_password=True,
    )

    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Could not create user. Check for duplicate details.", "error")
        return redirect(url_for("admin.users"))

    flash(
        f"User {user.username} created successfully. They must change this "
        "password on first sign-in.",
        "success",
    )
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/role", methods=["POST"])
@admin_required
def update_user_role(user_id):
    user = _get_user_or_404(user_id)
    role = (request.form.get("role") or "").strip().lower()

    if role not in VALID_ROLES:
        abort(400, description="Invalid role.")

    if user.id == current_user.id and role != user.role:
        flash("You cannot change your own role.", "error")
        return redirect(url_for("admin.users"))

    if (
        user.role == "admin"
        and role != "admin"
        and _cannot_remove_last_active_admin(user)
    ):
        flash("Cannot demote the last active administrator.", "error")
        return redirect(url_for("admin.users"))

    user.role = role
    db.session.commit()
    flash(f"Updated {user.username} role to {role}.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/status", methods=["POST"])
@admin_required
def update_user_status(user_id):
    user = _get_user_or_404(user_id)
    action = (request.form.get("action") or "").strip().lower()

    if action not in {"activate", "deactivate"}:
        abort(400, description="Invalid account status action.")

    if action == "deactivate" and user.id == current_user.id:
        flash("You cannot deactivate your own account.", "error")
        return redirect(url_for("admin.users"))

    if action == "deactivate" and _cannot_remove_last_active_admin(user):
        flash("Cannot deactivate the last active administrator.", "error")
        return redirect(url_for("admin.users"))

    user.is_active = action == "activate"
    db.session.commit()

    status = "activated" if user.is_active else "deactivated"
    flash(f"User {user.username} was {status}.", "success")
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/password", methods=["POST"])
@admin_required
def reset_user_password(user_id):
    user = _get_user_or_404(user_id)
    password = request.form.get("password") or ""

    if len(password) < MINIMUM_PASSWORD_LENGTH:
        flash(
            f"Password must contain at least {MINIMUM_PASSWORD_LENGTH} characters.",
            "error",
        )
        return redirect(url_for("admin.users"))

    # The administrator explicitly supplied the new password, so it is the
    # account's active password immediately. The user can later change it
    # through their own account page.
    user.password_hash = generate_password_hash(password)
    user.must_change_password = False
    user.session_version += 1
    db.session.commit()

    # If an administrator resets their own password, refresh only this active
    # session. Every other browser and remember-me token now has an old version.
    if user.id == current_user.id:
        login_user(user, remember=False, fresh=True)

    flash(
        f"Password updated for {user.username}. "
        "Other signed-in sessions have been invalidated.",
        "success",
    )
    return redirect(url_for("admin.users"))
