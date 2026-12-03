# views.py

import logging
from urllib.parse import urlparse

from flask import jsonify, request
from flask_login import current_user

from dfai.config import get_runtime_llm_client
from dfai.conversation_manager import (
    ConversationNotFound,
    UserNotFound,
    conversation_manager,
)
from dfai.web_scraper import WebScraper


class _LLMClientProxy:
    """Resolve the client from the active app so admin config changes apply."""

    def send_message(self, *args, **kwargs):
        return get_runtime_llm_client().send_message(*args, **kwargs)

    def summarise_content(self, *args, **kwargs):
        return get_runtime_llm_client().summarise_content(*args, **kwargs)


llm_client = _LLMClientProxy()
web_scraper = WebScraper()


def generate_response():
    """
    Process a chat request using the authenticated user's conversation history.
    """

    data = request.get_json(silent=True) or {}

    user_input = data.get("user_input")
    url = data.get("search_query")
    supplied_conversation_id = data.get("conversation_id")

    if not isinstance(user_input, str) or not user_input.strip():
        return jsonify({"error": "No input provided"}), 400

    user_id = current_user.id

    # Validate the supplied conversation identifier.
    if supplied_conversation_id is not None:
        try:
            supplied_conversation_id = int(supplied_conversation_id)
            if supplied_conversation_id <= 0:
                raise ValueError
        except TypeError, ValueError:
            return jsonify({"error": "Invalid conversation ID"}), 400

    try:
        conversation_id = conversation_manager.get_or_create_conversation(
            user_id,
            supplied_conversation_id,
        )

        history_summary = conversation_manager.get_history_summary(
            user_id,
            conversation_id,
        )

    except ConversationNotFound:
        return jsonify({"error": "Conversation not found"}), 404

    except UserNotFound:
        return jsonify({"error": "Authenticated user is unavailable."}), 401

    surmised_content = fetch_and_summarise(url)

    chat_output = (
        f"\nUSER INPUT:\n{user_input}\n\n"
        f"\nWEB CONTENT:\n{surmised_content}\n\n"
        f"\nCHAT HISTORY:\n{history_summary}\n\n"
    )

    response_text = llm_client.send_message(
        user_input,
        history_summary,
        surmised_content,
    )

    conversation_manager.add_exchange(
        user_id,
        conversation_id,
        user_input,
        response_text,
    )

    return jsonify(
        {
            "conversation_id": conversation_id,
            "response": response_text,
            "chat_output": chat_output,
        }
    )


def fetch_and_summarise(url: str) -> str:
    """
    Fetch and summarise webpage content when a URL is provided.
    """

    if not url:
        return "No URL provided."

    try:
        verify_url = urlparse(url)

        if verify_url.scheme not in {"http", "https"} or not verify_url.netloc:
            raise ValueError("Only HTTP and HTTPS URLs are supported.")

        retrieved_content = web_scraper.fetch_content_from_url(url)

        if retrieved_content:
            return llm_client.summarise_content(retrieved_content)

        return "No relevant information found on the web."

    except Exception:
        logging.exception("Error fetching content")
        return "Error fetching content"
