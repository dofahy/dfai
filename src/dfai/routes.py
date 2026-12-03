# routes.py

from urllib.parse import urljoin, urlparse

from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import func, select
from werkzeug.security import check_password_hash, generate_password_hash

from dfai.conversation_manager import (
    ConversationNotFound,
    UserNotFound,
    conversation_manager,
)
from dfai.extensions import db
from dfai.models import User
from dfai.views import generate_response

bp = Blueprint("bp", __name__)

# A dummy hash keeps the password-hash verification path broadly consistent
# for unknown usernames and known usernames.
_DUMMY_PASSWORD_HASH = generate_password_hash("not-a-real-user-password")


def _is_safe_redirect_target(target):
    if not target or "\\" in target:
        return False

    reference_url = urlparse(request.host_url)
    target_url = urlparse(urljoin(request.host_url, target))

    return (
        target_url.scheme in {"http", "https"}
        and reference_url.netloc == target_url.netloc
    )


def _parse_conversation_id(value, required=False):
    if value is None:
        if required:
            raise ValueError("Conversation ID is required.")
        return None

    try:
        conversation_id = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid conversation ID.") from exc

    if conversation_id <= 0:
        raise ValueError("Invalid conversation ID.")

    return conversation_id


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        destination = (
            url_for("bp.change_password")
            if current_user.must_change_password
            else url_for("bp.index")
        )
        return redirect(destination)

    next_url = request.form.get("next") or request.args.get("next", "")

    if request.method == "POST":
        username = (request.form.get("username") or "").strip().lower()
        password = request.form.get("password") or ""

        user = None
        if username:
            user = db.session.scalar(
                select(User).where(func.lower(User.username) == username)
            )

        password_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
        password_matches = check_password_hash(password_hash, password)

        if user is None or not user.is_active or not password_matches:
            flash("Invalid username or password.", "error")
        else:
            # Discard pre-authentication session state before establishing the
            # authenticated session. The CSRF token is reissued on the next GET.
            session.clear()
            login_user(user, remember=False, fresh=True)
            session.permanent = True

            if user.must_change_password:
                return redirect(url_for("bp.change_password"))

            if _is_safe_redirect_target(next_url):
                return redirect(next_url)

            return redirect(url_for("bp.index"))

    return render_template("login.html", next_url=next_url)


@bp.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    """Allow every signed-in user to change their password."""
    forced_change = current_user.must_change_password

    if request.method == "POST":
        current_password = request.form.get("current_password") or ""
        new_password = request.form.get("new_password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        if not forced_change and not check_password_hash(
            current_user.password_hash, current_password
        ):
            flash("The current password is incorrect.", "error")
        elif len(new_password) < 12:
            flash("The new password must contain at least 12 characters.", "error")
        elif new_password != confirm_password:
            flash("The new passwords do not match.", "error")
        elif check_password_hash(current_user.password_hash, new_password):
            flash("Choose a password different from your current password.", "error")
        else:
            current_user.password_hash = generate_password_hash(new_password)
            current_user.must_change_password = False
            current_user.session_version += 1
            db.session.commit()
            # Keep the current browser signed in under the new version while
            # invalidating all other sessions and remember-me tokens.
            login_user(current_user, remember=False, fresh=True)
            session.permanent = True
            flash("Password updated successfully.", "success")
            return redirect(url_for("bp.index"))

    return render_template("change_password.html", forced_change=forced_change)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for("bp.login"))


@bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    if request.method == "POST":
        return generate_response()

    return render_template("index.html")


@bp.route("/clear_memory", methods=["POST"])
@login_required
def clear_memory():
    data = request.get_json(silent=True) or {}

    try:
        conversation_id = _parse_conversation_id(data.get("conversation_id"))

        new_id = conversation_manager.start_new_conversation(
            current_user.id,
            conversation_id,
        )

        return jsonify(
            {
                "message": (
                    "New conversation started. "
                    "Previous conversation retained in archives."
                ),
                "conversation_id": new_id,
            }
        )

    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    except ConversationNotFound:
        return jsonify({"error": "Conversation not found"}), 404

    except UserNotFound:
        return jsonify({"error": "Authenticated user is unavailable."}), 401


@bp.route("/view_log")
@login_required
def view_log():
    try:
        conversation_id = _parse_conversation_id(
            request.args.get("conversation_id"),
            required=True,
        )

        transcript = conversation_manager.get_transcript(
            current_user.id,
            conversation_id,
        )

        return transcript, 200, {"Content-Type": "text/plain; charset=utf-8"}

    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    except ConversationNotFound:
        return jsonify({"error": "Conversation not found"}), 404

    except UserNotFound:
        return jsonify({"error": "Authenticated user is unavailable."}), 401


@bp.route("/delete_log", methods=["POST"])
@login_required
def delete_log():
    data = request.get_json(silent=True) or {}

    try:
        conversation_id = _parse_conversation_id(
            data.get("conversation_id"),
            required=True,
        )

        new_id = conversation_manager.delete_and_start_new(
            current_user.id,
            conversation_id,
        )

        return jsonify(
            {
                "message": "Conversation deleted successfully.",
                "conversation_id": new_id,
            }
        )

    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    except ConversationNotFound:
        return jsonify({"error": "Conversation not found"}), 404

    except UserNotFound:
        return jsonify({"error": "Authenticated user is unavailable."}), 401


@bp.route("/archive_log", methods=["POST"])
@login_required
def archive_log():
    data = request.get_json(silent=True) or {}

    try:
        conversation_id = _parse_conversation_id(
            data.get("conversation_id"),
            required=True,
        )

        new_id = conversation_manager.start_new_conversation(
            current_user.id,
            conversation_id,
        )

        return jsonify(
            {
                "message": "Conversation archived successfully.",
                "conversation_id": new_id,
            }
        )

    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    except ConversationNotFound:
        return jsonify({"error": "Conversation not found"}), 404

    except UserNotFound:
        return jsonify({"error": "Authenticated user is unavailable."}), 401


@bp.route("/list_archives")
@login_required
def list_archives():
    try:
        archives = conversation_manager.list_archives(current_user.id)
        return jsonify(archives)

    except UserNotFound:
        return jsonify({"error": "Authenticated user is unavailable."}), 401


@bp.route("/unarchive_log", methods=["POST"])
@login_required
def unarchive_log():
    data = request.get_json(silent=True) or {}

    try:
        conversation_id = _parse_conversation_id(
            data.get("conversation_id"),
            required=True,
        )

        restored_id = conversation_manager.restore_conversation(
            current_user.id,
            conversation_id,
        )

        return jsonify(
            {
                "message": "Conversation restored successfully.",
                "conversation_id": restored_id,
            }
        )

    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    except ConversationNotFound:
        return jsonify({"error": "Archived conversation not found"}), 404

    except UserNotFound:
        return jsonify({"error": "Authenticated user is unavailable."}), 401
