from unittest.mock import MagicMock, patch

import oci

from dfai.llm_client import OCIClient


def create_oci_client():
    with (
        patch("oci.config.from_file", return_value={"dummy": "value"}),
        patch("oci.generative_ai_inference.GenerativeAiInferenceClient"),
    ):
        return OCIClient(
            config_profile="TEST_PROFILE",
            compartment_id="compartment_id",
            endpoint="https://example.com",
            model_id="test-model",
        )


def test_oci_initialization():
    client = create_oci_client()

    assert client.compartment_id == "compartment_id"
    assert client.model_id == "test-model"
    assert client.config == {"dummy": "value"}


def test_safe_text_content():
    client = create_oci_client()

    result = client.safe_text_content("Test text")

    assert isinstance(
        result,
        oci.generative_ai_inference.models.TextContent,
    )
    assert result.text == "Test text"


def test_send_message_returns_string():
    client = create_oci_client()

    mock_response = MagicMock()
    mock_response.data.chat_response.choices = [
        MagicMock(message=MagicMock(content=[MagicMock(text="Response Text")]))
    ]

    client.client.chat.return_value = mock_response

    result = client.send_message("Hello", "", "")

    assert result == "Response Text"
    client.client.chat.assert_called_once()


def test_summarise_content():
    client = create_oci_client()

    with patch.object(
        client,
        "send_message",
        return_value="Summarised Text",
    ) as mock_send:
        result = client.summarise_content("Some content")

    assert result == "Summarised Text"
    mock_send.assert_called_once()

    prompt = mock_send.call_args.args[0]
    assert "Some content" in prompt
