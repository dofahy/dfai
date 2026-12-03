import re
from datetime import timedelta

import pytest
from bs4 import BeautifulSoup
from werkzeug.security import check_password_hash, generate_password_hash

from dfai.app import create_app
from dfai.extensions import db
from dfai.models import User


@pytest.fixture
def security_app():
    """Create an application with CSRF protection enabled."""

    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "authentication-test-secret-key",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
            "WTF_CSRF_ENABLED": True,
            "SESSION_COOKIE_SECURE": False,
        }
    )

    with app.app_context():
        db.create_all()

        active_user = User(
            username="auth-user",
            email="auth@example.com",
            password_hash=generate_password_hash("correct-password"),
            is_active=True,
        )
        inactive_user = User(
            username="inactive-user",
            email="inactive@example.com",
            password_hash=generate_password_hash("correct-password"),
            is_active=False,
        )

        db.session.add_all([active_user, inactive_user])
        db.session.commit()

        app.config["ACTIVE_USER_ID"] = active_user.id
        app.config["INACTIVE_USER_ID"] = inactive_user.id
        app.config["ACTIVE_PASSWORD_HASH"] = active_user.password_hash

    yield app

    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


@pytest.fixture
def security_client(security_app):
    return security_app.test_client()


def get_csrf_token(response):
    match = re.search(
        rb'<input type="hidden" name="csrf_token" value="([^"]+)"',
        response.data,
    )
    assert match is not None
    return match.group(1).decode()


def sign_in(client, username="auth-user", password="correct-password"):
    login_page = client.get("/login")
    csrf_token = get_csrf_token(login_page)

    return client.post(
        "/login",
        data={
            "csrf_token": csrf_token,
            "username": username,
            "password": password,
        },
        follow_redirects=False,
    )


def test_login_page_is_available_to_anonymous_users(security_client):
    response = security_client.get("/login")

    assert response.status_code == 200
    assert b'name="username"' in response.data
    assert b'name="password"' in response.data
    assert b'name="csrf_token"' in response.data


def test_successful_login_establishes_authenticated_session(
    security_client,
):
    response = sign_in(security_client, username="AUTH-USER")

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")

    home_response = security_client.get("/")
    assert home_response.status_code == 200
    soup = BeautifulSoup(home_response.data, "html.parser")

    username = soup.select_one(".topbar__user")

    assert username is not None
    assert username.get_text(strip=True) == "auth-user"


def test_cli_created_user_can_sign_in(security_app):
    runner = security_app.test_cli_runner()
    result = runner.invoke(
        args=["create-user"],
        input="cli-user\ncli@example.com\ncli-password\ncli-password\n",
    )

    assert result.exit_code == 0, result.output

    client = security_app.test_client()
    response = sign_in(
        client,
        username="cli-user",
        password="cli-password",
    )

    assert response.status_code == 302
    assert client.get("/").status_code == 200


def test_cli_rejects_short_passwords(security_app):
    runner = security_app.test_cli_runner()
    result = runner.invoke(
        args=["create-user"],
        input="weak-user\nweak@example.com\nshort\nshort\n",
    )

    assert result.exit_code != 0
    assert "at least 12 characters" in result.output


def test_login_rejects_incorrect_password(security_client):
    response = sign_in(security_client, password="incorrect-password")

    assert response.status_code == 200
    assert b"Invalid username or password." in response.data


def test_login_rejects_unknown_username(security_client):
    response = sign_in(security_client, username="unknown-user")

    assert response.status_code == 200
    assert b"Invalid username or password." in response.data
    assert b"unknown-user" not in response.data


def test_login_rejects_inactive_user(security_client):
    response = sign_in(
        security_client,
        username="inactive-user",
        password="correct-password",
    )

    assert response.status_code == 200
    assert b"Invalid username or password." in response.data


def test_login_rejects_empty_credentials(security_client):
    login_page = security_client.get("/login")
    csrf_token = get_csrf_token(login_page)

    response = security_client.post(
        "/login",
        data={"csrf_token": csrf_token, "username": "", "password": ""},
    )

    assert response.status_code == 200
    assert b"Invalid username or password." in response.data


def test_login_rejects_external_next_redirect(security_client):
    login_page = security_client.get("/login?next=https://attacker.example")
    csrf_token = get_csrf_token(login_page)

    response = security_client.post(
        "/login",
        data={
            "csrf_token": csrf_token,
            "username": "auth-user",
            "password": "correct-password",
            "next": "https://attacker.example",
        },
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")


def test_logout_terminates_authenticated_session(security_client):
    sign_in(security_client)

    home_page = security_client.get("/")
    token_match = re.search(
        rb'<meta name="csrf-token" content="([^"]+)"',
        home_page.data,
    )
    assert token_match is not None

    response = security_client.post(
        "/logout",
        data={"csrf_token": token_match.group(1).decode()},
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")

    home_response = security_client.get("/")
    assert home_response.status_code == 302
    assert "/login" in home_response.headers["Location"]


def test_logout_only_accepts_post(security_client):
    sign_in(security_client)

    response = security_client.get("/logout")

    assert response.status_code == 405


def test_unauthenticated_browser_request_redirects_to_login(
    security_client,
):
    response = security_client.get("/")

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_unauthenticated_api_request_returns_json_401(security_client):
    response = security_client.get("/list_archives")

    assert response.status_code == 401
    assert response.json == {"error": "Authentication required."}


def test_unauthenticated_json_post_returns_json_401_after_csrf_validation(
    security_client,
):
    login_page = security_client.get("/login")
    csrf_token = get_csrf_token(login_page)

    response = security_client.post(
        "/clear_memory",
        json={},
        headers={"X-CSRFToken": csrf_token},
    )

    assert response.status_code == 401
    assert response.json == {"error": "Authentication required."}


def test_login_requires_csrf_token(security_client):
    response = security_client.post(
        "/login",
        data={"username": "auth-user", "password": "correct-password"},
    )

    assert response.status_code == 400
    assert b"CSRF token missing or invalid" in response.data


def test_json_post_requires_csrf_token(security_client):
    sign_in(security_client)

    response = security_client.post("/clear_memory", json={})

    assert response.status_code == 400
    assert response.json == {"error": "CSRF token missing or invalid."}


def test_invalid_session_user_id_is_treated_as_anonymous(security_client):
    with security_client.session_transaction() as session:
        session["_user_id"] = "not-an-integer"
        session["_fresh"] = True

    response = security_client.get("/")

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_inactive_session_user_is_treated_as_anonymous(
    security_client,
    security_app,
):
    with security_client.session_transaction() as session:
        session["_user_id"] = str(security_app.config["INACTIVE_USER_ID"])
        session["_fresh"] = True

    response = security_client.get("/")

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/", None),
        ("POST", "/", {"user_input": "Hello"}),
        ("POST", "/clear_memory", {}),
        ("GET", "/view_log?conversation_id=1", None),
        ("POST", "/delete_log", {"conversation_id": 1}),
        ("POST", "/archive_log", {"conversation_id": 1}),
        ("GET", "/list_archives", None),
        ("POST", "/unarchive_log", {"conversation_id": 1}),
        ("POST", "/logout", None),
    ],
)
def test_all_application_routes_require_authentication(
    security_client,
    method,
    path,
    payload,
):
    login_page = security_client.get("/login")
    csrf_token = get_csrf_token(login_page)
    headers = {"X-CSRFToken": csrf_token}

    response = security_client.open(
        path,
        method=method,
        json=payload if method == "POST" else None,
        headers=headers,
    )

    if method == "GET" and path == "/":
        assert response.status_code == 302
        assert "/login" in response.headers["Location"]
    else:
        assert response.status_code == 401
        assert response.json == {"error": "Authentication required."}


def test_valid_csrf_header_allows_authenticated_json_post(security_client):
    sign_in(security_client)

    home_page = security_client.get("/")
    token_match = re.search(
        rb'<meta name="csrf-token" content="([^"]+)"',
        home_page.data,
    )
    assert token_match is not None

    response = security_client.post(
        "/clear_memory",
        json={},
        headers={"X-CSRFToken": token_match.group(1).decode()},
    )

    assert response.status_code == 200
    assert response.json["conversation_id"] is not None


def test_password_is_stored_as_a_hash(security_app):
    password_hash = security_app.config["ACTIVE_PASSWORD_HASH"]

    assert password_hash != "correct-password"
    assert check_password_hash(password_hash, "correct-password")
    assert not check_password_hash(password_hash, "incorrect-password")


def test_session_cookie_security_attributes(security_client):
    response = sign_in(security_client)
    cookie = response.headers.get("Set-Cookie", "")

    assert "Expires=" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=Lax" in cookie

    with security_client.session_transaction() as sess:
        assert sess.permanent is True

    assert security_client.application.permanent_session_lifetime == timedelta(hours=12)


def test_regular_user_can_change_password_from_account_page(security_app):
    client = security_app.test_client()
    sign_in(client)

    page = client.get("/change-password")
    assert page.status_code == 200
    assert b'name="current_password"' in page.data

    csrf_token = get_csrf_token(page)
    response = client.post(
        "/change-password",
        data={
            "csrf_token": csrf_token,
            "current_password": "correct-password",
            "new_password": "replacement-password-2026",
            "confirm_password": "replacement-password-2026",
        },
    )

    assert response.status_code == 302
    with security_app.app_context():
        user = db.session.get(User, security_app.config["ACTIVE_USER_ID"])
        assert check_password_hash(user.password_hash, "replacement-password-2026")
        assert user.must_change_password is False


def test_self_service_password_change_invalidates_other_sessions_and_keeps_current(
    security_app,
):
    client = security_app.test_client()
    sign_in(client)

    other_client = security_app.test_client()
    with security_app.app_context():
        user = db.session.get(User, security_app.config["ACTIVE_USER_ID"])
        old_session_identity = user.get_id()

    with other_client.session_transaction() as session:
        session["_user_id"] = old_session_identity
        session["_fresh"] = True

    page = client.get("/change-password")
    response = client.post(
        "/change-password",
        data={
            "csrf_token": get_csrf_token(page),
            "current_password": "correct-password",
            "new_password": "replacement-password-2026",
            "confirm_password": "replacement-password-2026",
        },
    )

    assert response.status_code == 302
    assert client.get("/").status_code == 200

    stale_response = other_client.get("/")
    assert stale_response.status_code == 302
    assert "/login" in stale_response.headers["Location"]

    with security_app.app_context():
        user = db.session.get(User, security_app.config["ACTIVE_USER_ID"])
        assert user.session_version == 1


def test_forced_password_change_does_not_request_temporary_password(security_app):
    with security_app.app_context():
        user = db.session.get(User, security_app.config["ACTIVE_USER_ID"])
        user.must_change_password = True
        user.password_hash = generate_password_hash("temporary-password")
        db.session.commit()

    client = security_app.test_client()
    login_response = sign_in(
        client,
        username="auth-user",
        password="temporary-password",
    )
    assert login_response.status_code == 302

    page = client.get("/change-password")
    assert page.status_code == 200
    assert b'name="current_password"' not in page.data

    response = client.post(
        "/change-password",
        data={
            "csrf_token": get_csrf_token(page),
            "new_password": "replacement-password-2026",
            "confirm_password": "replacement-password-2026",
        },
    )

    assert response.status_code == 302
    with security_app.app_context():
        user = db.session.get(User, security_app.config["ACTIVE_USER_ID"])
        assert check_password_hash(user.password_hash, "replacement-password-2026")
        assert user.must_change_password is False


def test_unauthenticated_browser_logout_redirects_to_login(security_client):
    login_page = security_client.get("/login")
    csrf_token = get_csrf_token(login_page)

    response = security_client.post(
        "/logout",
        headers={"Accept": "text/html", "X-CSRFToken": csrf_token},
    )

    assert response.status_code == 302
    assert "/login" in response.headers["Location"]
