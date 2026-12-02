"""
Tests for the application-facing LLMClient interface.
"""

from unittest.mock import patch

import pytest

from dfai.llm_client import LLMClient


def test_default_provider():
    """The default provider should be canned."""

    with patch("dfai.llm_client.CannedResponseClient") as mock:
        client = LLMClient()

    assert client.provider == "canned"
    mock.assert_called_once()


def test_ollama_initialization():
    """Verify Ollama provider selection and configuration."""

    client = LLMClient(
        provider="ollama",
        ollama_base_url="http://localhost:11434",
        ollama_model="gemma4:12b",
        ollama_timeout=300,
    )

    assert client.provider == "ollama"
    assert client.client.ollama_base_url == "http://localhost:11434"
    assert client.client.ollama_model == "gemma4:12b"
    assert client.client.ollama_timeout == 300


def test_invalid_provider():
    """Unsupported providers must be rejected."""

    with pytest.raises(ValueError):
        LLMClient(provider="invalid")


def test_send_message_delegates_to_provider():
    """Verify that the facade delegates message generation."""

    client = LLMClient(provider="ollama")

    with patch.object(
        client.client,
        "send_message",
        return_value="Test response",
    ) as mock_send:
        result = client.send_message(
            "Hello",
            "Previous history",
            "Retrieved content",
        )

    assert result == "Test response"

    mock_send.assert_called_once_with(
        "Hello",
        "Previous history",
        "Retrieved content",
    )


def test_summarise_content_delegates_to_provider():
    """Verify that summarisation is delegated to the provider."""

    client = LLMClient(provider="ollama")

    with patch.object(
        client.client,
        "summarise_content",
        return_value="Test summary",
    ) as mock_summary:
        result = client.summarise_content("Some content")

    assert result == "Test summary"
    mock_summary.assert_called_once_with("Some content")


def test_safe_text_content_ollama():
    """Ollama uses ordinary Python strings."""

    client = LLMClient(provider="ollama")

    result = client.safe_text_content("Test text")

    assert result == "Test text"


def test_count_tokens_string():
    """Verify approximate word counting."""

    result = LLMClient.count_tokens("This is a test message")

    assert result == 5


def test_count_tokens_list():
    """Verify word counting for multiple strings."""

    result = LLMClient.count_tokens(
        [
            "This is the first message",
            "Second message here",
        ]
    )

    assert result == 8


def test_count_tokens_empty():
    """Empty input should have zero tokens."""

    assert LLMClient.count_tokens("") == 0
    assert LLMClient.count_tokens(None) == 0


def test_truncate_messages():
    """Verify that messages are truncated at the configured limit."""

    client = LLMClient(provider="ollama")

    messages = [
        {"role": "user", "content": "First message"},
        {"role": "assistant", "content": "Second message"},
        {"role": "user", "content": "Third message"},
    ]

    result = client.truncate_messages(messages, max_tokens=3)

    assert len(result) == 1
    assert result[0] == messages[0]
