"""
Author: Donal Fahy
Contributing:

This module tests the initialization, methods, and behaviors of the LLMClient,
mocking external dependencies to isolate functionality.
"""

import unittest
from unittest.mock import patch, MagicMock
import oci
from llm_client import LLMClient


class TestLLMClient(unittest.TestCase):
    """
    Test suite for the LLMClient class.

    This class contains tests for the initialization and methods of the LLMClient,
    ensuring correct behavior and interaction with mocked dependencies.
    """

    @patch("oci.config.from_file")
    @patch("oci.generative_ai_inference.GenerativeAiInferenceClient")
    def setUp(self, mock_client, mock_config):
        """
        Set up the test environment before each test.

        Mocks the OCI configuration and client initialization, creating an
        instance of LLMClient with mocked parameters.
        """
        mock_config.return_value = {"dummy_config": "value"}
        self.mock_client_instance = MagicMock()
        mock_client.return_value = self.mock_client_instance

        self.llm_client = LLMClient(
            config_profile="TEST_PROFILE",
            compartment_id="compartment_id",
            endpoint="endpoint",
        )

    def test_init(self):
        """
        Test LLMClient initialization.

        Verifies that the LLMClient is initialized with the correct parameters
        and that the client has not been called yet.
        """
        self.assertEqual(self.llm_client.compartment_id, "compartment_id")
        self.assertEqual(self.llm_client.max_tokens, 800)
        self.assertEqual(self.llm_client.config["dummy_config"], "value")
        self.mock_client_instance.assert_not_called()

    def test_safe_text_content(self):
        """
        Test the safe_text_content method.

        Ensures that safe_text_content creates a proper TextContent object
        from a given string and handles empty input correctly.
        """
        mock_text = "Test text"
        result = self.llm_client.safe_text_content(mock_text)
        self.assertEqual(result.text, mock_text)

        result_empty = self.llm_client.safe_text_content(None)
        self.assertEqual(result_empty.text, "")

    @patch("oci.generative_ai_inference.models.Message")
    def test_send_message(self, mock_message):
        """
        Test the send_message method.

        Mocks the chat method and verifies that send_message constructs the
        correct request and returns the expected response structure.
        """
        mock_response = MagicMock()
        mock_response.data.chat_response.choices = [
            MagicMock(message=MagicMock(content=[MagicMock(text="Response Text")]))
        ]
        self.mock_client_instance.chat.return_value = mock_response

        message_content = "Hello!"
        chat_history = [{"question": "How are you?", "answer": "I'm fine"}]
        retrieved_docs = "doc1"

        mock_message.return_value.content = [MagicMock(text="Hello!")]

        response = self.llm_client.send_message(
            message_content, chat_history, retrieved_docs
        )

        self.mock_client_instance.chat.assert_called_once()
        self.assertEqual(
            response.chat_response.choices[0].message.content[0].text, "Response Text"
        )

    @patch("oci.generative_ai_inference.models.Message")
    def test_truncate_messages(self, mock_message):
        """
        Test the truncate_messages method.

        Ensures that truncate_messages handles a list of messages correctly
        and returns a truncated version with at least one message.
        """
        mock_message.return_value.content = [MagicMock(text="This is a test message")]
        messages = [mock_message() for _ in range(5)]

        truncated = self.llm_client.truncate_messages(messages)
        self.assertGreaterEqual(len(truncated), 1)

    def test_count_tokens(self):
        """
        Test the count_tokens method.

        Validates that count_tokens correctly counts words in strings,
        lists of strings, and TextContent objects, including edge cases.
        """
        text = "This is a test message"
        result = self.llm_client.count_tokens(text)
        self.assertEqual(result, 5)

        text_list = ["This is the first message", "Second message here"]
        result = self.llm_client.count_tokens(text_list)
        self.assertEqual(result, 8)

        mock_text_content = MagicMock(
            spec=oci.generative_ai_inference.models.TextContent
        )
        mock_text_content.text = "Mocked TextContent message"
        result = self.llm_client.count_tokens(mock_text_content)
        self.assertEqual(result, 3)

        mock_empty_text_content = MagicMock(
            spec=oci.generative_ai_inference.models.TextContent
        )
        mock_empty_text_content.text = ""
        result = self.llm_client.count_tokens(mock_empty_text_content)
        self.assertEqual(result, 0)

    @patch("oci.generative_ai_inference.models.Message")
    def test_summarise_content(self, mock_message):
        """
        Test the summarise_content method.

        Mocks the send_message method and verifies that summarise_content
        returns the expected summarised text.
        """
        mock_summary_response = MagicMock()
        mock_summary_response.chat_response.choices = [
            MagicMock(message=MagicMock(content=[MagicMock(text="Summarised Text")]))
        ]
        self.llm_client.send_message = MagicMock(return_value=mock_summary_response)

        content = "This is the content to summarise."
        chat_history = []

        summary = self.llm_client.summarise_content(content, chat_history)
        self.assertEqual(summary, "Summarised Text")


if __name__ == "__main__":
    unittest.main()
