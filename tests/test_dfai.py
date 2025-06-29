"""
Author: Donal Fahy
Contributing:

Tests:
- SizeChecker: Verifies splitting of long text.
- App Routes:
    - GET request to the index route.
    - POST request handling for empty user input.
    - POST request with no URL.
    - POST request with a valid URL and mocking responses.
    - Clearing chat memory via the clear_memory route.
"""

import unittest
import json
from unittest.mock import patch, Mock
from app import app, size_checker


class TestSizeChecker(unittest.TestCase):
    """Tests for the size_checker function."""

    def test_size_checker_splits_text(self):
        """Test that long text is correctly split into chunks."""
        long_text = "word " * 5000
        result = size_checker(long_text, chunk_size=1000)
        self.assertTrue(len(result) > 0)


class TestAppRoutes(unittest.TestCase):
    """Tests for the Flask app routes."""

    def setUp(self):
        """Set up the test client for the Flask app."""
        self.app = app.test_client()
        self.app.testing = True

    def test_get_request(self):
        """Test the GET request to the index route."""
        response = self.app.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"<!DOCTYPE html>", response.data)

    def test_post_request_empty_user_input(self):
        """Test POST request with empty user input returns a 400 error."""
        response = self.app.post(
            "/",
            data=json.dumps({"user_input": "", "search_query": "http://example.com"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json, {"error": "No input provided"})

    def test_post_request_no_url(self):
        """Test POST request with no search query URL."""
        response = self.app.post(
            "/",
            data=json.dumps({"user_input": "Hello", "search_query": ""}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("No content retrieved.", response.json["debug_info"])

    def test_post_request_with_url(self):
        """Test POST request with valid user input and search query URL."""
        with unittest.mock.patch(
            "dfai.internet_search.fetch_content_from_url", return_value="some content"
        ):
            with unittest.mock.patch(
                "dfai.llm_client.summarise_content", return_value="summarised content"
            ):
                with unittest.mock.patch(
                    "dfai.llm_client.send_message",
                    return_value=Mock(
                        chat_response=Mock(
                            choices=[
                                Mock(
                                    message=Mock(
                                        content=[Mock(text="summarised content")]
                                    )
                                )
                            ]
                        )
                    ),
                ):
                    response = self.app.post(
                        "/",
                        data=json.dumps(
                            {
                                "user_input": "Hello",
                                "search_query": "http://example.com",
                            }
                        ),
                        content_type="application/json",
                    )
                    self.assertEqual(response.status_code, 200)
                    self.assertIn("summarised content", response.json["response"])
                    self.assertIn("URL:", response.json["debug_info"])

    @patch("dfai.chat_memory")
    def test_clear_memory_route(self, mock_chat_memory):
        """Test POST request to clear chat memory."""
        mock_chat_memory.clear.return_value = None

        response = self.app.post("/clear_memory")

        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertIn("message", data)
        self.assertEqual(data["message"], "Chat memory cleared successfully")
        mock_chat_memory.clear.assert_called_once()


if __name__ == "__main__":
    unittest.main()
