import pytest

import dfai.llm_client as llm_module
from dfai.llm_client import CannedResponseClient


@pytest.fixture
def response_file(tmp_path):
    """Create a temporary canned response file."""

    path = tmp_path / "responses.txt"

    path.write_text(
        "# Test responses\nFirst response.\n\nSecond response.\nThird response.\n",
        encoding="utf-8",
    )

    return path


def test_initialization(response_file):
    """Verify that responses are loaded correctly."""

    client = CannedResponseClient(response_file=response_file)

    assert len(client.responses) == 3
    assert "First response." in client.responses
    assert "Second response." in client.responses
    assert "Third response." in client.responses


def test_random_response_selection(response_file):
    """Verify that a selected response comes from the response file."""

    client = CannedResponseClient(response_file=response_file)

    response = client.send_message(
        user_input="Explain quantum computing",
    )

    assert isinstance(response, str)
    assert response in client.responses


def test_random_response_selection_is_deterministic(
    response_file,
    monkeypatch,
):
    """Verify predictable response selection when random.choice is mocked."""

    client = CannedResponseClient(response_file=response_file)

    monkeypatch.setattr(
        llm_module.random,
        "choice",
        lambda responses: responses[0],
    )

    response = client.send_message("Any question")

    assert response == "First response."


def test_input_does_not_affect_response(response_file, monkeypatch):
    """Verify that user input does not influence canned responses."""

    client = CannedResponseClient(response_file=response_file)

    monkeypatch.setattr(
        llm_module.random,
        "choice",
        lambda responses: responses[0],
    )

    first = client.send_message("Tell me about Python")
    second = client.send_message("What is the weather?")

    assert first == second


def test_summarise_content(response_file, monkeypatch):
    """Verify that summarisation returns a canned response."""

    client = CannedResponseClient(response_file=response_file)

    monkeypatch.setattr(
        llm_module.random,
        "choice",
        lambda responses: responses[1],
    )

    result = client.summarise_content("Some lengthy content.")

    assert result == "Second response."


def test_missing_response_file_raises_error(tmp_path):
    """Verify that a missing response file is rejected."""

    missing_file = tmp_path / "missing.txt"

    with pytest.raises(FileNotFoundError):
        CannedResponseClient(response_file=missing_file)


def test_empty_response_file_raises_error(tmp_path):
    """Verify that an empty response file is rejected."""

    empty_file = tmp_path / "empty.txt"
    empty_file.write_text("", encoding="utf-8")

    with pytest.raises(ValueError):
        CannedResponseClient(response_file=empty_file)
