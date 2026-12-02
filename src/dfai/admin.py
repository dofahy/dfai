"""Administrative routes for managing DFAI users."""

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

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
    )

    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        flash("Could not create user. Check for duplicate details.", "error")
        return redirect(url_for("admin.users"))

    flash(f"User {user.username} created successfully.", "success")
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

    user.password_hash = generate_password_hash(password)
    db.session.commit()
    flash(
        f"Password updated for {user.username}. "
        "Existing signed-in sessions are not revoked.",
        "success",
    )
    return redirect(url_for("admin.users"))
