"""
Author: Donal Fahy
Contributing:
"""

import re
import oci


class LLMClient:
    """
    An interface to interact with the LLM service.
    This is designed for Llama LLMs. They treat the final user block as the current prompt.
    The OCI module documentation https://pypi.org/project/oci/
    """

    def __init__(
        self,
        config_profile="DEFAULT",
        compartment_id="",
        endpoint="",
        dfai_conf="",
        model_id="",
    ):
        self.dfai_conf = dfai_conf
        self.config = oci.config.from_file(dfai_conf, config_profile)
        self.client = oci.generative_ai_inference.GenerativeAiInferenceClient(
            config=self.config,
            service_endpoint=endpoint,
            retry_strategy=oci.retry.NoneRetryStrategy(),
            timeout=(10, 240),
        )
        self.chat_detail = oci.generative_ai_inference.models.ChatDetails()
        self.compartment_id = compartment_id
        self.model_id = model_id

    def send_message(self, user_input, history_summary, surmised_content):
        """Sends a message to the LLM service and returns the response."""

        prompt = f"""<|begin_of_text|>
        <|start_header_id|>system<|end_header_id|>{surmised_content}<|eot_id|>
        {history_summary}
        <|start_header_id|>user<|end_header_id|>{user_input}<|eot_id|>
        """

        # OCI’s current GenerativeAiInference service doesn't support multi-message arrays for Llama 3.
        messages = [
            oci.generative_ai_inference.models.Message(
                role="USER",  # So send as a single user message as per Llama 3 requirements.
                content=[self.safe_text_content(prompt)],
            )
        ]

        # ## DEBUG: Check the structure of messages
        # for msg in messages:
        #     print(f"Message role: {msg.role}, content: {msg.content}")

        # Calculate tokens being sent
        # To do - move this to its own function and add it to debug output.
        # tokens_sent = sum(
        #     self.count_tokens(content.text)
        #     for message in messages
        #     for content in message.content
        # )
        # print(f"Tokens sent (approx): {tokens_sent}")

        # Create and send the chat request
        chat_request = oci.generative_ai_inference.models.GenericChatRequest(
            api_format=oci.generative_ai_inference.models.BaseChatRequest.API_FORMAT_GENERIC,
            messages=messages,
            temperature=0.5,
            frequency_penalty=0.5,
            top_p=0.95,
            top_k=-1,
        )

        # Set serving mode
        self.chat_detail.serving_mode = (
            oci.generative_ai_inference.models.OnDemandServingMode(
                model_id=self.model_id
            )
        )
        self.chat_detail.chat_request = chat_request
        self.chat_detail.compartment_id = self.compartment_id

        response = self.client.chat(self.chat_detail)

        # Calculate tokens received
        # response_text = response.data.chat_response.choices[0].message.content[0].text
        # tokens_received = self.count_tokens(response_text)
        # print(f"Tokens received (approx): {tokens_received}")

        return response.data

    def safe_text_content(self, text):
        """Safe text formatting by converting the input text to a TextContent object."""
        return oci.generative_ai_inference.models.TextContent(
            text=str(text) if text else ""
        )

    def summarise_content(self, content):
        """Summarises the given content using the LLM service."""
        summary_prompt = (
            f"Extract facts from this text. "
            f"Do not interpret or add just extract. "
            f"Prioritise software development information if any. "
            f"Begin: :\n{content}"
        )
        # Send request to LLM for summarisation
        summary_response = self.send_message(summary_prompt, "", [])

        # Extract summarised text
        surmised_content = (
            summary_response.chat_response.choices[0].message.content[0].text
        )
        return surmised_content

    ## Needs work, new models have large contexts:
    def truncate_messages(self, messages):
        """Truncates the list of messages to fit within the maximum allowed tokens."""
        context_length = 4000
        max_allowed_tokens = context_length  # - self.max_tokens
        total_tokens = 0
        truncated_messages = []

        for message in messages:
            # Extract the full text from the message
            message_text = message.content[0].text
            message_tokens = self.count_tokens(message_text)

            if total_tokens + message_tokens > max_allowed_tokens:
                break

            truncated_messages.append(message)
            total_tokens += message_tokens

        # print(f"The truncated messages are: {truncated_messages}")
        return truncated_messages

    ## Needs work, new models have large contexts:
    def count_tokens(self, text_fields):
        """Counts the number of tokens in the input text."""

        # Handle case where input is a string
        if isinstance(text_fields, str):
            text_fragments = [text_fields]
        # Handle case where input is a list of strings or TextContent objects
        elif isinstance(text_fields, list):
            text_fragments = [
                field if isinstance(field, str) else field.text
                for field in text_fields
                if (
                    isinstance(field, str)
                    or isinstance(field, oci.generative_ai_inference.models.TextContent)
                )
            ]
        # Handle case where input is a TextContent object
        elif isinstance(text_fields, oci.generative_ai_inference.models.TextContent):
            text_fragments = [text_fields.text] if text_fields.text.strip() else []
        else:
            raise TypeError(
                "text_fields must be a string, a list of strings, or a TextContent object"
            )

        # Combine and clean up the text
        combined_text = " ".join(text_fragments)
        combined_text = re.sub(r"\s+", " ", combined_text).strip()

        # Return the number of tokens
        return len(combined_text.split())
