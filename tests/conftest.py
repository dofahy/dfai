import pytest
from werkzeug.security import generate_password_hash

from dfai.app import create_app
from dfai.extensions import db
from dfai.models import User


@pytest.fixture
def db_app():
    """Create an isolated application with an in-memory SQLite database."""

    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "unit-test-secret-key",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
            "WTF_CSRF_ENABLED": False,
            "SESSION_COOKIE_SECURE": False,
        }
    )

    with app.app_context():
        db.create_all()

        user = User(
            username="test-user",
            email="test@example.com",
            password_hash=generate_password_hash("test-password"),
            is_active=True,
        )

        db.session.add(user)
        db.session.commit()

        app.config["TEST_USER_ID"] = user.id

    yield app

    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


@pytest.fixture
def db_user_id(db_app):
    """Return the ID of the test user."""

    return db_app.config["TEST_USER_ID"]


@pytest.fixture
def db_client(db_app, db_user_id):
    """Provide a test client authenticated as the primary test user."""

    client = db_app.test_client()

    with client.session_transaction() as session:
        session["_user_id"] = str(db_user_id)
        session["_fresh"] = True

    return client


@pytest.fixture
def db_anon_client(db_app):
    """Provide a test client without an authenticated session."""

    return db_app.test_client()
