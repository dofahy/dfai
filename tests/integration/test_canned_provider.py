from pathlib import Path

import pytest

from dfai.llm_client import CannedResponseClient, LLMClient

RESPONSE_DIR = (
    Path(__file__).resolve().parents[2] / "src" / "dfai" / "data" / "responses"
)


@pytest.mark.parametrize(
    "personality",
    [
        "drunken",
        "professional",
        "sarcastic",
        "pirate",
    ],
)
def test_personality_response_files(personality):
    """Verify that every personality file can be loaded and used."""

    response_file = RESPONSE_DIR / f"{personality}.txt"

    assert response_file.is_file()

    client = CannedResponseClient(response_file=response_file)

    assert len(client.responses) > 0

    response = client.send_message("Test input")

    assert response in client.responses


def test_default_response_file():
    """Verify that the default response file is available."""

    client = CannedResponseClient()

    assert len(client.responses) > 0


def test_llm_client_selects_canned_provider():
    """Verify integration with the application-facing LLMClient."""

    client = LLMClient(provider="canned")

    assert isinstance(client.client, CannedResponseClient)

    response = client.send_message("Anything at all")

    assert response in client.client.responses


def test_canned_provider_summarisation():
    """Verify that LLMClient delegates summarisation correctly."""

    client = LLMClient(provider="canned")

    response = client.summarise_content("Some test content.")

    assert response in client.client.responses
