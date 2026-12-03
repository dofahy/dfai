import sqlite3
from contextlib import closing

from bs4 import BeautifulSoup
from sqlalchemy import delete, select
from werkzeug.security import check_password_hash, generate_password_hash

from dfai.app import create_app, migrate_legacy_database, seed_default_admin
from dfai.config import (
    CONFIG_DIR,
    PROJECT_ROOT,
    get_runtime_config_dir,
    is_development_mode,
)
from dfai.extensions import db
from dfai.models import User


def test_first_run_seeds_one_admin_with_forced_password_change(db_app):
    with db_app.app_context():
        db.session.execute(delete(User))
        db.session.commit()

        generated_password = seed_default_admin()
        administrator = db.session.scalar(select(User).where(User.username == "admin"))

        assert generated_password
        assert administrator is not None
        assert administrator.email == "admin@localhost"
        assert administrator.role == "admin"
        assert administrator.must_change_password is True
        assert check_password_hash(administrator.password_hash, generated_password)
        assert seed_default_admin() is None


def test_existing_database_is_not_seeded_with_a_second_account(db_app):
    with db_app.app_context():
        assert seed_default_admin() is None
        assert db.session.scalar(select(User).where(User.username == "admin")) is None


def test_first_sign_in_requires_password_change(db_app):
    with db_app.app_context():
        user = db.session.get(User, db_app.config["TEST_USER_ID"])
        user.must_change_password = True
        user.password_hash = generate_password_hash("temporary-password")
        db.session.commit()
        user_id = user.id

    client = db_app.test_client()
    login_response = client.post(
        "/login",
        data={"username": "test-user", "password": "temporary-password"},
    )
    assert login_response.status_code == 302
    assert login_response.headers["Location"].endswith("/change-password")

    home_response = client.get("/")
    assert home_response.status_code == 302
    assert home_response.headers["Location"].endswith("/change-password")

    change_response = client.post(
        "/change-password",
        data={
            "current_password": "temporary-password",
            "new_password": "a-new-strong-password",
            "confirm_password": "a-new-strong-password",
        },
    )
    assert change_response.status_code == 302
    assert change_response.headers["Location"].endswith("/")

    with db_app.app_context():
        user = db.session.get(User, user_id)
        assert user.must_change_password is False
        assert check_password_hash(user.password_hash, "a-new-strong-password")

    assert client.get("/").status_code == 200


def test_unauthenticated_api_requests_receive_json_401(db_anon_client):
    response = db_anon_client.post("/clear_memory", json={})

    assert response.status_code == 401
    assert response.is_json
    assert response.json == {"error": "Authentication required."}


def test_browser_navigation_receives_login_redirect(db_anon_client):
    response = db_anon_client.get("/", headers={"Accept": "text/html"})

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_api_route_receives_json_401_even_with_html_accept(db_anon_client):
    response = db_anon_client.get(
        "/list_archives",
        headers={"Accept": "text/html"},
    )

    assert response.status_code == 401
    assert response.is_json
    assert response.json == {"error": "Authentication required."}


def test_admin_can_open_application_configuration(db_app):
    with db_app.app_context():
        user = db.session.get(User, db_app.config["TEST_USER_ID"])
        user.role = "admin"
        db.session.commit()
        user_id = user.id

    client = db_app.test_client()
    with client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True

    response = client.get("/admin/settings")

    assert response.status_code == 200
    soup = BeautifulSoup(response.data, "html.parser")
    assert "Application configuration." in soup.get_text(" ", strip=True)
    assert b"INFERENCE PROVIDER" in response.data


def test_legacy_database_is_copied_without_modifying_source(tmp_path):
    legacy_database = tmp_path / "instance" / "dfai.sqlite3"
    migrated_database = tmp_path / "data" / "dfai.sqlite3"
    legacy_database.parent.mkdir()

    with closing(sqlite3.connect(legacy_database)) as connection:
        connection.execute("CREATE TABLE retained_data (value TEXT NOT NULL)")
        connection.execute("INSERT INTO retained_data (value) VALUES (?)", ("kept",))
        connection.commit()

    assert migrate_legacy_database(legacy_database, migrated_database) is True
    assert legacy_database.is_file()

    with closing(sqlite3.connect(migrated_database)) as connection:
        result = connection.execute("SELECT value FROM retained_data").fetchone()

    assert result == ("kept",)
    assert migrate_legacy_database(legacy_database, migrated_database) is False


def test_fetch_to_browser_route_negotiates_json_error(db_anon_client):
    response = db_anon_client.get(
        "/",
        headers={"Accept": "application/json"},
    )

    assert response.status_code == 401
    assert response.is_json
    assert response.json == {"error": "Authentication required."}


def test_source_checkout_uses_workspace_runtime_storage(monkeypatch):
    monkeypatch.setenv("DFAI_ENV", "development")
    settings = {"DFAI_ENV": "development"}

    assert is_development_mode(settings) is True
    assert get_runtime_config_dir(settings) == PROJECT_ROOT / "instance"

    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "runtime-path-test-key",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "WTF_CSRF_ENABLED": False,
        }
    )
    assert app.instance_path == str(PROJECT_ROOT / "instance")


def test_production_mode_uses_platform_configuration_directory():
    settings = {"DFAI_ENV": "production"}

    assert is_development_mode(settings) is False
    assert get_runtime_config_dir(settings) == CONFIG_DIR
