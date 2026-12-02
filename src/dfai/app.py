# app.py

import logging
import secrets
from datetime import timedelta
from pathlib import Path

from flask import Flask, jsonify, redirect, request, url_for
from flask_wtf.csrf import CSRFError

from dfai.config import config, production
from dfai.extensions import csrf, db, login_manager, migrate


def create_app(test_config=None):
    instance_path = Path(__file__).resolve().parents[2] / "instance"

    app = Flask(
        __name__,
        instance_path=str(instance_path),
        instance_relative_config=True,
    )

    app.config.from_mapping(
        SECRET_KEY=config.get("SECRET_KEY"),
        SQLALCHEMY_DATABASE_URI=(
            config.get("SQLALCHEMY_DATABASE_URI") or "sqlite:///dfai.sqlite3"
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=production,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        SESSION_REFRESH_EACH_REQUEST=False,
        WTF_CSRF_ENABLED=True,
        # Flask-WTF / ItsDangerous expects max_age as integer seconds.
        WTF_CSRF_TIME_LIMIT=12 * 60 * 60,
    )

    if test_config is not None:
        app.config.update(test_config)

    if not app.config.get("SECRET_KEY"):
        if production:
            raise RuntimeError(
                "SECRET_KEY must be configured when production mode is enabled."
            )

        app.config["SECRET_KEY"] = secrets.token_hex(32)
        logging.getLogger(__name__).warning(
            "SECRET_KEY is not configured; using a temporary development key. "
            "Set SECRET_KEY in config/.env to preserve sessions across restarts."
        )

    Path(app.instance_path).mkdir(
        parents=True,
        exist_ok=True,
    )

    db.init_app(app)

    # Ensure all model classes are registered with SQLAlchemy.
    from dfai.models import User

    login_manager.init_app(app)
    login_manager.login_view = "bp.login"
    login_manager.login_message = "Please log in to access this page."
    login_manager.login_message_category = "info"

    @login_manager.user_loader
    def load_user(user_id):
        try:
            parsed_user_id = int(user_id)
        except TypeError, ValueError:
            return None

        user = db.session.get(User, parsed_user_id)

        if user is None or not user.is_active:
            return None

        return user

    @login_manager.unauthorized_handler
    def handle_unauthorised_request():
        # Only the browser's main page receives an HTML login redirect.
        # API and fetch() requests receive JSON so callers do not parse a
        # login page as an API response.
        is_browser_page = request.path == "/" or request.path.startswith("/admin/")
        if is_browser_page and request.method == "GET":
            next_url = request.full_path if request.query_string else request.path
            return redirect(url_for("bp.login", next=next_url))

        return jsonify({"error": "Authentication required."}), 401

    csrf.init_app(app)
    migrate.init_app(app, db)

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        message = "CSRF token missing or invalid."

        if request.is_json:
            return jsonify({"error": message}), 400

        return message, 400

    from dfai.admin import admin_bp
    from dfai.commands import register_commands
    from dfai.routes import bp

    app.register_blueprint(bp)
    app.register_blueprint(admin_bp)
    register_commands(app)

    if production:
        logging.getLogger("werkzeug").setLevel(logging.INFO)

    return app


if __name__ == "__main__":
    if production:
        raise RuntimeError(
            "Use a production WSGI server to run the application."
        )

    create_app().run(host="127.0.0.1", debug=True)
