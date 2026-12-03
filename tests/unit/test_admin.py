import re
from urllib.parse import parse_qs, urlparse

import pytest
from bs4 import BeautifulSoup
from sqlalchemy import select
from werkzeug.security import check_password_hash, generate_password_hash

from dfai.app import create_app
from dfai.extensions import db
from dfai.models import User


@pytest.fixture
def admin_user(db_app, db_user_id):
    with db_app.app_context():
        user = db.session.get(User, db_user_id)
        user.role = "admin"
        db.session.commit()
    return db_user_id


@pytest.fixture
def admin_client(db_app, admin_user):
    client = db_app.test_client()
    with client.session_transaction() as session:
        session["_user_id"] = str(admin_user)
        session["_fresh"] = True
    return client


def create_user(db_app, username="other-user", role="user", is_active=True):
    with db_app.app_context():
        user = User(
            username=username,
            email=f"{username}@example.com",
            password_hash=generate_password_hash("initial-password"),
            role=role,
            is_active=is_active,
        )
        db.session.add(user)
        db.session.commit()
        return user.id


def test_anonymous_user_is_redirected_to_login_from_admin_page(db_anon_client):
    response = db_anon_client.get("/admin/users")

    assert response.status_code == 302

    redirect = urlparse(response.headers["Location"])

    assert redirect.path == "/login"
    assert parse_qs(redirect.query)["next"] == ["/admin/users"]


def test_regular_user_is_forbidden_from_admin_page(db_client):
    response = db_client.get("/admin/users")

    assert response.status_code == 403


def test_admin_can_access_user_management_and_sees_navigation(admin_client):
    response = admin_client.get("/admin/users")

    assert response.status_code == 200

    soup = BeautifulSoup(response.data, "html.parser")
    page_text = soup.get_text(" ", strip=True)

    assert "User administration." in page_text
    assert "Create user" in page_text

    home_response = admin_client.get("/")
    assert home_response.status_code == 200

    home_soup = BeautifulSoup(home_response.data, "html.parser")
    admin_link = home_soup.find("a", href="/admin/users")

    assert admin_link is not None


def test_regular_user_does_not_see_admin_navigation(db_client):
    response = db_client.get("/")

    assert response.status_code == 200
    assert b"Administration" not in response.data


def test_cli_can_promote_existing_user_to_admin(db_app):
    runner = db_app.test_cli_runner()
    result = runner.invoke(
        args=["set-user-role", "test-user", "admin"],
    )

    assert result.exit_code == 0, result.output
    with db_app.app_context():
        user = db.session.scalar(select(User).where(User.username == "test-user"))
        assert user.role == "admin"


def test_cli_cannot_demote_the_last_active_admin(db_app, admin_user):
    runner = db_app.test_cli_runner()
    result = runner.invoke(
        args=["set-user-role", "test-user", "user"],
    )

    assert result.exit_code != 0
    assert "last active administrator" in result.output
    with db_app.app_context():
        user = db.session.get(User, admin_user)
        assert user.role == "admin"


def test_admin_can_create_standard_user(admin_client, db_app):
    response = admin_client.post(
        "/admin/users/new",
        data={
            "username": "new-user",
            "email": "new-user@example.com",
            "password": "long-enough-password",
            "role": "user",
        },
    )

    assert response.status_code == 302

    with db_app.app_context():
        user = db.session.scalar(select(User).where(User.username == "new-user"))
        assert user is not None
        assert user.role == "user"
        assert user.is_active is True
        assert user.must_change_password is True
        assert check_password_hash(user.password_hash, "long-enough-password")


def test_admin_can_create_another_administrator(admin_client, db_app):
    response = admin_client.post(
        "/admin/users/new",
        data={
            "username": "second-admin",
            "email": "second-admin@example.com",
            "password": "long-enough-password",
            "role": "admin",
        },
    )

    assert response.status_code == 302
    with db_app.app_context():
        user = db.session.scalar(select(User).where(User.username == "second-admin"))
        assert user.role == "admin"


def test_standard_user_cannot_create_accounts(db_client):
    response = db_client.post(
        "/admin/users/new",
        data={
            "username": "unauthorised-user",
            "email": "unauthorised@example.com",
            "password": "long-enough-password",
            "role": "admin",
        },
    )

    assert response.status_code == 403


def test_admin_rejects_invalid_role_when_creating_user(admin_client):
    response = admin_client.post(
        "/admin/users/new",
        data={
            "username": "bad-role",
            "email": "bad-role@example.com",
            "password": "long-enough-password",
            "role": "superuser",
        },
    )

    assert response.status_code == 400


def test_admin_rejects_short_password_when_creating_user(admin_client):
    response = admin_client.post(
        "/admin/users/new",
        data={
            "username": "short-password",
            "email": "short-password@example.com",
            "password": "short",
            "role": "user",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"at least 12 characters" in response.data


def test_admin_can_change_another_users_role(admin_client, db_app):
    user_id = create_user(db_app)

    response = admin_client.post(
        f"/admin/users/{user_id}/role",
        data={"role": "admin"},
    )

    assert response.status_code == 302
    with db_app.app_context():
        assert db.session.get(User, user_id).role == "admin"


def test_admin_cannot_change_own_role(admin_client, db_app, admin_user):
    response = admin_client.post(
        f"/admin/users/{admin_user}/role",
        data={"role": "user"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"You cannot change your own role" in response.data
    with db_app.app_context():
        assert db.session.get(User, admin_user).role == "admin"


def test_admin_cannot_deactivate_own_account(admin_client, db_app, admin_user):
    response = admin_client.post(
        f"/admin/users/{admin_user}/status",
        data={"action": "deactivate"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"You cannot deactivate your own account" in response.data
    with db_app.app_context():
        assert db.session.get(User, admin_user).is_active is True


def test_last_active_admin_cannot_be_demoted(admin_client, db_app, admin_user):
    response = admin_client.post(
        f"/admin/users/{admin_user}/role",
        data={"role": "user"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    with db_app.app_context():
        assert db.session.get(User, admin_user).role == "admin"


def test_last_active_admin_cannot_be_deactivated(admin_client, db_app, admin_user):
    user_id = create_user(db_app, username="second-user")
    # The current administrator remains the only active admin.
    response = admin_client.post(
        f"/admin/users/{admin_user}/status",
        data={"action": "deactivate"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    with db_app.app_context():
        assert db.session.get(User, admin_user).is_active is True
        assert db.session.get(User, user_id).is_active is True


def test_another_admin_can_be_demoted_when_two_active_admins_exist(
    admin_client,
    db_app,
):
    other_admin_id = create_user(
        db_app,
        username="other-admin",
        role="admin",
    )

    response = admin_client.post(
        f"/admin/users/{other_admin_id}/role",
        data={"role": "user"},
    )

    assert response.status_code == 302
    with db_app.app_context():
        assert db.session.get(User, other_admin_id).role == "user"


def test_admin_can_deactivate_and_reactivate_another_user(admin_client, db_app):
    user_id = create_user(db_app)

    deactivate_response = admin_client.post(
        f"/admin/users/{user_id}/status",
        data={"action": "deactivate"},
    )
    assert deactivate_response.status_code == 302

    with db_app.app_context():
        assert db.session.get(User, user_id).is_active is False

    activate_response = admin_client.post(
        f"/admin/users/{user_id}/status",
        data={"action": "activate"},
    )
    assert activate_response.status_code == 302

    with db_app.app_context():
        assert db.session.get(User, user_id).is_active is True


def test_deactivated_user_is_rejected_by_the_user_loader(
    admin_client,
    db_app,
):
    user_id = create_user(db_app)
    other_client = db_app.test_client()
    with other_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True

    deactivate_response = admin_client.post(
        f"/admin/users/{user_id}/status",
        data={"action": "deactivate"},
    )
    assert deactivate_response.status_code == 302

    response = other_client.get("/")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_admin_can_reset_another_users_password(admin_client, db_app):
    user_id = create_user(db_app)

    response = admin_client.post(
        f"/admin/users/{user_id}/password",
        data={"password": "replacement-password"},
    )

    assert response.status_code == 302
    with db_app.app_context():
        user = db.session.get(User, user_id)
        assert check_password_hash(user.password_hash, "replacement-password")
        assert not check_password_hash(user.password_hash, "initial-password")
        assert user.must_change_password is False


def test_admin_password_reset_invalidates_existing_user_sessions(admin_client, db_app):
    user_id = create_user(db_app)
    existing_session = db_app.test_client()

    with db_app.app_context():
        user = db.session.get(User, user_id)
        old_session_identity = user.get_id()

    with existing_session.session_transaction() as session:
        session["_user_id"] = old_session_identity
        session["_fresh"] = True

    response = admin_client.post(
        f"/admin/users/{user_id}/password",
        data={"password": "replacement-password"},
    )

    assert response.status_code == 302
    with db_app.app_context():
        user = db.session.get(User, user_id)
        assert user.session_version == 1

    stale_response = existing_session.get("/")
    assert stale_response.status_code == 302
    assert "/login" in stale_response.headers["Location"]


def test_admin_resetting_own_password_keeps_current_session(
    admin_client, db_app, admin_user
):
    response = admin_client.post(
        f"/admin/users/{admin_user}/password",
        data={"password": "replacement-password"},
    )

    assert response.status_code == 302
    assert admin_client.get("/admin/users").status_code == 200

    with db_app.app_context():
        user = db.session.get(User, admin_user)
        assert user.session_version == 1


def test_admin_rejects_short_password_reset(admin_client, db_app):
    user_id = create_user(db_app)

    response = admin_client.post(
        f"/admin/users/{user_id}/password",
        data={"password": "short"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"at least 12 characters" in response.data
    with db_app.app_context():
        user = db.session.get(User, user_id)
        assert check_password_hash(user.password_hash, "initial-password")


def test_unknown_user_management_target_returns_404(admin_client):
    response = admin_client.post(
        "/admin/users/999999/role",
        data={"role": "admin"},
    )

    assert response.status_code == 404


def test_role_database_constraint_rejects_unknown_role(db_app):
    from sqlalchemy.exc import IntegrityError

    with db_app.app_context():
        user = User(
            username="invalid-role",
            email="invalid-role@example.com",
            password_hash=generate_password_hash("initial-password"),
            role="superuser",
        )
        db.session.add(user)
        with pytest.raises(IntegrityError):
            db.session.commit()
        db.session.rollback()


@pytest.fixture
def csrf_admin_client():
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "admin-csrf-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
            "WTF_CSRF_ENABLED": True,
            "SESSION_COOKIE_SECURE": False,
        }
    )

    with app.app_context():
        db.create_all()
        admin = User(
            username="csrf-admin",
            email="csrf-admin@example.com",
            password_hash=generate_password_hash("initial-password"),
            role="admin",
            is_active=True,
        )
        db.session.add(admin)
        db.session.commit()
        admin_id = admin.id

    client = app.test_client()
    login_page = client.get("/login")
    match = re.search(
        rb'<input type="hidden" name="csrf_token" value="([^"]+)"',
        login_page.data,
    )
    assert match is not None
    login_response = client.post(
        "/login",
        data={
            "csrf_token": match.group(1).decode(),
            "username": "csrf-admin",
            "password": "initial-password",
        },
    )
    assert login_response.status_code == 302

    yield app, client, admin_id

    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


def test_admin_post_requires_csrf_token(csrf_admin_client):
    _app, client, _admin_id = csrf_admin_client

    response = client.post(
        "/admin/users/new",
        data={
            "username": "no-csrf",
            "email": "no-csrf@example.com",
            "password": "long-enough-password",
            "role": "user",
        },
    )

    assert response.status_code == 400
    assert b"CSRF token missing or invalid" in response.data
