"""
Author: Donal Fahy
Contributing:
"""

import logging
from urllib.parse import urlparse
from flask import request, jsonify
from config import chat_memory, llm_client, file_manager, web_scraper


def generate_response():
    """
    Handles the sending of input to the LLM and extracting its response.
    Adds the chat history to memory and logs it to a text file.
    """
    chat_output = ""
    response_text = ""
    data = request.json
    user_input = data.get("user_input")
    url = data.get("search_query")

    if not user_input:
        return jsonify({"error": "No input provided"}), 400

    # If a URL was provided, grab the content, pass it to LLM for summarising, then add it to users prompt to improve answer.
    surmised_content = fetch_and_summarise(url)

    # Sending the history is essential as the LLM has no knowledge of the conversation otherwise.
    history_summary = chat_memory.get_history_summary()

    # Send the above to the debug output window for the user to look back at conversation.
    chat_output += f"\nUSER INPUT:\n{user_input}\n\n"
    chat_output += f"\nWEB CONTENT:\n{surmised_content}\n\n"
    chat_output += f"\nCHAT HISTORY:\n{history_summary}\n\n"

    # Now send the above to the LLM and store the response it returns.
    llm_response = llm_client.send_message(
        user_input, history_summary, surmised_content
    )

    # Extract the data from its response.
    response_text = extract_llm_response(llm_response)

    # Save the LLM message and user input to a log file for later use.
    file_manager.save_chat(user_input, response_text)

    # Record the conversation to send to the LLM with the next prompt.
    chat_memory.add_entry(user_input, response_text)

    return jsonify({"response": response_text, "chat_output": chat_output})


def fetch_and_summarise(url: str) -> str:
    """
    Get page content, pass it to LLM for summarising, and add it to user's current message.
    Always prepend the fixed suggestions on prompt design as surmised_content.
    """
    # Fixed suggestions summary from previous response
    surmised_content = (
        "You are a static Llama 3.3 model hosted on OCI. "
        "You do not have real-time knowledge updates. "
        "Rely on user-provided information for the most recent facts."
    )

    retrieved_content = ""
    fetched_summary = ""

    if url:

        try:
            verify_url = urlparse(url)
            if not all([verify_url.scheme, verify_url.netloc]):
                raise ValueError("Invalid URL")
            retrieved_content = web_scraper.fetch_content_from_url(url)
            if retrieved_content:
                fetched_summary = llm_client.summarise_content(retrieved_content)
            else:
                fetched_summary = "No relevant information found on the web."
        except Exception as e:
            logging.exception("Error fetching content")
            fetched_summary = "Error fetching content"
    else:
        fetched_summary = "No URL provided."

    # Append fetched summary after static prompt.
    combined_summary = f"{surmised_content}\n{fetched_summary}"

    return combined_summary


def extract_llm_response(llm_response):
    """
    The LLM returns a JSON chat_response with metadata so need to extract the text.
    """
    try:
        response_text = llm_response.chat_response.choices[0].message.content[0].text
    except (IndexError, AttributeError) as e:
        logging.warning(f"Failed to extract LLM response: {e}")
        response_text = f"Error extracting response: {str(e)}"
    return response_text
