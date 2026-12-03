from unittest.mock import patch

import pytest
from sqlalchemy import select

from dfai.extensions import db
from dfai.models import Message


def test_fetch_and_summarise_without_url():
    """No URL should return the default message."""

    from dfai.views import fetch_and_summarise

    result = fetch_and_summarise("")

    assert result == "No URL provided."


@pytest.mark.parametrize("url", ["http://example.com", "https://example.com"])
def test_fetch_and_summarise_success(url):
    """HTTP and HTTPS webpage content should be summarised."""

    from dfai.views import fetch_and_summarise

    with (
        patch(
            "dfai.views.web_scraper.fetch_content_from_url",
            return_value="Retrieved content",
        ) as mock_fetch,
        patch(
            "dfai.views.llm_client.summarise_content",
            return_value="Summarised content",
        ) as mock_summarise,
    ):
        result = fetch_and_summarise(url)

    assert result == "Summarised content"

    mock_fetch.assert_called_once_with(url)
    mock_summarise.assert_called_once_with("Retrieved content")


def test_fetch_and_summarise_empty_content():
    """Empty webpage content should return an appropriate message."""

    from dfai.views import fetch_and_summarise

    with patch(
        "dfai.views.web_scraper.fetch_content_from_url",
        return_value="",
    ):
        result = fetch_and_summarise("https://example.com")

    assert result == "No relevant information found on the web."


def test_fetch_and_summarise_invalid_url():
    """An invalid URL should be handled without crashing."""

    from dfai.views import fetch_and_summarise

    result = fetch_and_summarise("not-a-valid-url")

    assert result == "Error fetching content"


def test_fetch_and_summarise_scraper_error():
    """Web scraper exceptions should be handled."""

    from dfai.views import fetch_and_summarise

    with patch(
        "dfai.views.web_scraper.fetch_content_from_url",
        side_effect=ConnectionError("Connection failed"),
    ):
        result = fetch_and_summarise("https://example.com")

    assert result == "Error fetching content"


def test_generate_response_invalid_conversation_id(db_client):
    """Malformed conversation IDs should return HTTP 400."""

    response = db_client.post(
        "/",
        json={
            "user_input": "Hello",
            "conversation_id": "invalid",
        },
    )

    assert response.status_code == 400
    assert response.json == {"error": "Invalid conversation ID"}


def test_generate_response_non_positive_conversation_id(db_client):
    """Non-positive conversation IDs should be rejected."""

    for conversation_id in (0, -1):
        response = db_client.post(
            "/",
            json={
                "user_input": "Hello",
                "conversation_id": conversation_id,
            },
        )

        assert response.status_code == 400


def test_generate_response_missing_conversation(
    db_client,
):
    """A nonexistent conversation should return HTTP 404."""

    response = db_client.post(
        "/",
        json={
            "user_input": "Hello",
            "conversation_id": 9999,
        },
    )

    assert response.status_code == 404
    assert response.json == {"error": "Conversation not found"}


def test_generate_response_requires_authentication(db_anon_client):
    """Chat requests require an authenticated user."""

    response = db_anon_client.post(
        "/",
        json={"user_input": "Hello"},
    )

    # The CSRF check is disabled in this functional-test fixture, so the
    # unauthenticated request reaches Flask-Login's API response handler.
    assert response.status_code == 401
    assert response.json == {"error": "Authentication required."}


def test_generate_response_uses_previous_history(
    db_client,
    db_app,
):
    """Subsequent requests should send persisted history to the LLM."""

    with patch(
        "dfai.views.llm_client.send_message",
        side_effect=["First response", "Second response"],
    ) as mock_send:
        first_response = db_client.post(
            "/",
            json={"user_input": "Remember the word ORANGE"},
        )

        conversation_id = first_response.json["conversation_id"]

        second_response = db_client.post(
            "/",
            json={
                "user_input": "What word did I ask you to remember?",
                "conversation_id": conversation_id,
            },
        )

    assert first_response.status_code == 200
    assert second_response.status_code == 200

    assert mock_send.call_count == 2

    second_history = mock_send.call_args_list[1].args[1]

    assert "Remember the word ORANGE" in second_history
    assert "First response" in second_history

    with db_app.app_context():
        messages = db.session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.id)
        ).all()

        assert len(messages) == 4


def test_generate_response_llm_receives_web_summary(
    db_client,
):
    """The summarised webpage should be supplied to the LLM."""

    with (
        patch(
            "dfai.views.web_scraper.fetch_content_from_url",
            return_value="Retrieved content",
        ),
        patch(
            "dfai.views.llm_client.summarise_content",
            return_value="Webpage summary",
        ),
        patch(
            "dfai.views.llm_client.send_message",
            return_value="Final response",
        ) as mock_send,
    ):
        response = db_client.post(
            "/",
            json={
                "user_input": "Summarise this page",
                "search_query": "https://example.com",
            },
        )

    assert response.status_code == 200

    mock_send.assert_called_once_with(
        "Summarise this page",
        "",
        "Webpage summary",
    )
