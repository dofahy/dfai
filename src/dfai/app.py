"""Flask application factory and runtime initialisation."""

from __future__ import annotations

import logging
import secrets
import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from typing import Any

import click
from flask import Flask, jsonify, redirect, request, url_for
from flask_login import current_user
from flask_migrate import upgrade
from flask_wtf.csrf import CSRFError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from dfai.config import (
    DATA_DIR,
    MIGRATIONS_DIR,
    PROJECT_ROOT,
    get_runtime_config_dir,
    get_secret_key,
    is_development_mode,
    load_settings,
)
from dfai.extensions import csrf, db, login_manager, migrate

API_ENDPOINTS = frozenset(
    {
        "bp.clear_memory",
        "bp.view_log",
        "bp.delete_log",
        "bp.archive_log",
        "bp.list_archives",
        "bp.unarchive_log",
    }
)


def _accepts_json() -> bool:
    """Identify API endpoints and fetch callers that require JSON errors."""
    if request.endpoint in API_ENDPOINTS:
        return True
    if request.endpoint == "bp.logout":
        # Ordinary browser form submissions prefer text/html. Test clients,
        # scripts and API consumers commonly omit Accept or send */*.
        return (
            request.accept_mimetypes["application/json"]
            >= request.accept_mimetypes["text/html"]
        )
    if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return True
    return (
        request.accept_mimetypes["application/json"]
        > request.accept_mimetypes["text/html"]
    )


def seed_default_admin() -> str | None:
    """Create the initial administrator when the database has no users."""
    from dfai.models import User

    if db.session.scalar(select(func.count(User.id))) > 0:
        return None

    password = secrets.token_urlsafe(24)
    administrator = User(
        username="admin",
        email="admin@localhost",
        password_hash=generate_password_hash(password),
        role="admin",
        is_active=True,
        must_change_password=True,
    )
    db.session.add(administrator)
    try:
        db.session.commit()
    except IntegrityError:
        # Another process may have completed first-run setup concurrently.
        db.session.rollback()
        return None
    return password


def migrate_legacy_database(legacy_path: Path, destination_path: Path) -> bool:
    """Copy the old project-local SQLite database without modifying its source."""
    if destination_path.exists() or not legacy_path.is_file():
        return False

    destination_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = destination_path.with_name(
        f".{destination_path.name}.migration-tmp"
    )
    temporary_path.unlink(missing_ok=True)

    try:
        with (
            closing(sqlite3.connect(legacy_path)) as source,
            closing(sqlite3.connect(temporary_path)) as destination,
        ):
            source.backup(destination)
        try:
            temporary_path.chmod(0o600)
        except OSError:
            # Windows uses ACLs rather than POSIX file mode permissions.
            pass
        if destination_path.exists():
            temporary_path.unlink(missing_ok=True)
            return False
        temporary_path.replace(destination_path)
    except sqlite3.Error as exc:
        temporary_path.unlink(missing_ok=True)
        raise RuntimeError(
            f"Unable to migrate the existing dfai database from {legacy_path}"
        ) from exc

    return True


def initialise_database(app: Flask, *, show_bootstrap_password: bool = True) -> None:
    """Apply packaged migrations and provision the initial administrator."""
    with app.app_context():
        upgrade(directory=str(MIGRATIONS_DIR))
        password = seed_default_admin()
        if password and show_bootstrap_password:
            click.echo("")
            click.echo("dfai first-run administrator account created")
            click.echo("Username: admin")
            click.echo("Email:    admin@localhost")
            click.echo(f"Password: {password}")
            click.echo("Sign in and change this password immediately.")
            click.echo("This password will not be displayed again.")
            click.echo("")


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    settings = load_settings()
    from dfai.config import ensure_private_directory

    development_mode = is_development_mode(settings)
    config_dir = get_runtime_config_dir(settings)
    ensure_private_directory(config_dir)

    if development_mode:
        # Never let a source-checkout developer database share the installed
        # application's ~/.local/share database.
        instance_path = config_dir
        default_database = instance_path / "dfai-dev.sqlite3"
        legacy_default = instance_path / "dfai.sqlite3"
        runtime_environment = "development"
    else:
        ensure_private_directory(DATA_DIR)
        instance_path = DATA_DIR / "instance"
        default_database = DATA_DIR / "dfai.sqlite3"
        legacy_default = PROJECT_ROOT / "instance" / "dfai.sqlite3"
        runtime_environment = "production"

    ensure_private_directory(instance_path)
    default_database_uri = f"sqlite:///{default_database.as_posix()}"
    database_uri = settings.get("SQLALCHEMY_DATABASE_URI") or default_database_uri

    # Migrate the original project-local database into the appropriate isolated
    # destination. Explicit custom database URIs are never copied over.
    if database_uri == default_database_uri:
        legacy_database_setting = settings.get("DFAI_LEGACY_DATABASE")
        if legacy_database_setting:
            legacy_database = Path(str(legacy_database_setting)).expanduser()
            if not legacy_database.is_absolute():
                legacy_database = PROJECT_ROOT / legacy_database
        else:
            legacy_database = legacy_default
        if migrate_legacy_database(legacy_database, default_database):
            logging.getLogger(__name__).info(
                "Migrated existing dfai database to %s", default_database
            )

    app = Flask(
        __name__,
        instance_path=str(instance_path),
        instance_relative_config=True,
    )
    app.config.from_mapping(
        SECRET_KEY=get_secret_key(settings),
        SQLALCHEMY_DATABASE_URI=database_uri,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=str(settings.get("production", "false")).lower()
        == "true",
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        SESSION_REFRESH_EACH_REQUEST=False,
        WTF_CSRF_ENABLED=True,
        WTF_CSRF_TIME_LIMIT=12 * 60 * 60,
        DFAI_HOST=settings.get("DFAI_HOST", "127.0.0.1"),
        DFAI_PORT=int(settings.get("DFAI_PORT", 5000)),
        DFAI_DEBUG=str(settings.get("DFAI_DEBUG", "false")).lower() == "true",
        DFAI_ENV=runtime_environment,
        DFAI_AUTO_INITIALISE=True,
    )

    if test_config is not None:
        app.config.update(test_config)

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("A persistent Flask SECRET_KEY could not be configured.")

    db.init_app(app)

    # Import all models before Flask-Migrate inspects the metadata.
    from dfai.models import User

    login_manager.init_app(app)
    login_manager.login_view = "bp.login"
    login_manager.login_message = "Please log in to access this page."
    login_manager.login_message_category = "info"

    @login_manager.user_loader
    def load_user(user_id: str) -> User | None:
        try:
            user_id_value, separator, session_version_value = user_id.partition(":")
            parsed_user_id = int(user_id_value)
            # Sessions issued before session-version support are treated as
            # version zero. They are invalidated the first time the account's
            # password is changed or reset.
            session_version = int(session_version_value) if separator else 0
            if parsed_user_id <= 0 or session_version < 0:
                return None
        except AttributeError, TypeError, ValueError:
            return None

        user = db.session.get(User, parsed_user_id)
        if (
            user is None
            or not user.is_active
            or user.session_version != session_version
        ):
            return None
        return user

    @login_manager.unauthorized_handler
    def handle_unauthorised_request():
        if _accepts_json():
            return jsonify({"error": "Authentication required."}), 401
        next_url = request.full_path if request.query_string else request.path
        return redirect(url_for("bp.login", next=next_url))

    @app.before_request
    def require_initial_password_change():
        if not current_user.is_authenticated or not current_user.must_change_password:
            return None

        allowed_endpoints = {"bp.change_password", "bp.logout", "static"}
        if request.endpoint in allowed_endpoints:
            return None

        if _accepts_json():
            return (
                jsonify(
                    {
                        "error": "Password change required.",
                        "password_change_required": True,
                    }
                ),
                403,
            )
        return redirect(url_for("bp.change_password"))

    csrf.init_app(app)
    migrate.init_app(app, db, directory=str(MIGRATIONS_DIR))

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error: CSRFError):
        message = "CSRF token missing or invalid."
        if _accepts_json():
            return jsonify({"error": message}), 400
        return message, 400

    from dfai.admin import admin_bp
    from dfai.commands import register_commands
    from dfai.routes import bp

    app.register_blueprint(bp)
    app.register_blueprint(admin_bp)
    register_commands(app)

    app.extensions["dfai_settings"] = settings

    if app.config.get("DFAI_AUTO_INITIALISE") and not app.testing:
        initialise_database(app)

    if settings.get("production", "false").strip().lower() == "true":
        logging.getLogger("werkzeug").setLevel(logging.INFO)

    return app
