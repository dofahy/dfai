"""
Integration tests for the database-backed Flask application.
"""

from unittest.mock import patch

import pytest
from sqlalchemy import select
from werkzeug.security import generate_password_hash

from dfai.app import create_app
from dfai.extensions import db
from dfai.models import Conversation, Message, User


@pytest.fixture
def app():
    """Create an isolated Flask application with an in-memory database."""

    test_app = create_app(
        {
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "SQLALCHEMY_TRACK_MODIFICATIONS": False,
            "SECRET_KEY": "integration-test-secret-key",
            "WTF_CSRF_ENABLED": False,
            "SESSION_COOKIE_SECURE": False,
        }
    )

    with test_app.app_context():
        db.create_all()

        user = User(
            username="test-user",
            email="test@example.com",
            password_hash=generate_password_hash("test-password"),
        )

        db.session.add(user)
        db.session.commit()

        test_app.config["TEST_USER_ID"] = user.id

    yield test_app

    with test_app.app_context():
        db.session.remove()
        db.drop_all()
        db.engine.dispose()


@pytest.fixture
def user_id(app):
    return app.config["TEST_USER_ID"]


@pytest.fixture
def client(app, user_id):
    """Provide a test client authenticated as the test user."""

    test_client = app.test_client()
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True
    return test_client


def test_get_request(client):
    """GET request should render the chatbot interface."""

    response = client.get("/")

    assert response.status_code == 200
    assert b"<!DOCTYPE html>" in response.data


def test_post_request_empty_user_input(client):
    """Empty user input should return HTTP 400."""

    response = client.post(
        "/",
        json={
            "user_input": "",
            "search_query": "https://example.com",
        },
    )

    assert response.status_code == 400
    assert response.json == {"error": "No input provided"}


def test_post_request_no_url(client, app, user_id):
    """A chat request without a URL should create a conversation."""

    with patch(
        "dfai.views.llm_client.send_message",
        return_value="Test response",
    ):
        response = client.post(
            "/",
            json={
                "user_input": "Hello",
                "search_query": "",
            },
        )

    assert response.status_code == 200
    assert response.json["response"] == "Test response"

    conversation_id = response.json["conversation_id"]

    assert conversation_id is not None

    with app.app_context():
        conversation = db.session.get(
            Conversation,
            conversation_id,
        )

        assert conversation is not None
        assert conversation.user_id == user_id

        messages = db.session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.id)
        ).all()

        assert len(messages) == 2

        assert messages[0].role == "user"
        assert messages[0].content == "Hello"

        assert messages[1].role == "assistant"
        assert messages[1].content == "Test response"


def test_post_request_with_url(client):
    """A chat request with a URL should fetch and summarise content."""

    url = "https://example.com"

    with (
        patch(
            "dfai.views.web_scraper.fetch_content_from_url",
            return_value="Some webpage content",
        ) as mock_fetch,
        patch(
            "dfai.views.llm_client.summarise_content",
            return_value="Summarised webpage content",
        ) as mock_summarise,
        patch(
            "dfai.views.llm_client.send_message",
            return_value="Final generated response",
        ) as mock_send,
    ):
        response = client.post(
            "/",
            json={
                "user_input": "Hello",
                "search_query": url,
            },
        )

    assert response.status_code == 200

    mock_fetch.assert_called_once_with(url)

    mock_summarise.assert_called_once_with("Some webpage content")

    mock_send.assert_called_once_with(
        "Hello",
        "",
        "Summarised webpage content",
    )

    assert response.json["response"] == "Final generated response"

    assert "Summarised webpage content" in response.json["chat_output"]


def test_existing_conversation_is_reused(client, app):
    """Subsequent messages should use the supplied conversation ID."""

    with patch(
        "dfai.views.llm_client.send_message",
        return_value="First response",
    ):
        first_response = client.post(
            "/",
            json={"user_input": "First message"},
        )

    conversation_id = first_response.json["conversation_id"]

    with patch(
        "dfai.views.llm_client.send_message",
        return_value="Second response",
    ):
        second_response = client.post(
            "/",
            json={
                "user_input": "Second message",
                "conversation_id": conversation_id,
            },
        )

    assert second_response.status_code == 200
    assert second_response.json["conversation_id"] == conversation_id

    with app.app_context():
        messages = db.session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.id)
        ).all()

        assert len(messages) == 4


def test_clear_memory_route(client, app):
    """Clearing memory should archive the previous conversation."""

    with patch(
        "dfai.views.llm_client.send_message",
        return_value="Test response",
    ):
        chat_response = client.post(
            "/",
            json={"user_input": "Hello"},
        )

    previous_id = chat_response.json["conversation_id"]

    response = client.post(
        "/clear_memory",
        json={"conversation_id": previous_id},
    )

    assert response.status_code == 200

    assert (
        response.json["message"] == "New conversation started. "
        "Previous conversation retained in archives."
    )

    new_id = response.json["conversation_id"]

    assert new_id != previous_id

    with app.app_context():
        previous = db.session.get(Conversation, previous_id)
        new = db.session.get(Conversation, new_id)

        assert previous is not None
        assert previous.archived_at is not None

        assert new is not None
        assert new.archived_at is None

        # The previous conversation's messages must remain.
        messages = db.session.scalars(
            select(Message).where(Message.conversation_id == previous_id)
        ).all()

        assert len(messages) == 2
