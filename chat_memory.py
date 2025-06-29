"""
Author: Donal Fahy
Contributing:
"""


class ChatMemory:
    """
    The chat needs to be stored and sent with the next message so the LLM is 
    aware of the conversation.
    """

    def __init__(self):
        self.history = []

    def add_entry(self, user_input, response):
        """
        Build a list of the conversation.
        Slice the history to keep the most recent 10 entries.
        This avoids exceeding the token limit.
        """
        self.history.append({"question": user_input, "answer": response})
        if len(self.history) > 10:
            self.history = self.history[-10:]

    def get_history_summary(self):
        """
        Format the list to send to the LLM with the next prompt.
        This is the format for Llama prompts.
        """
        return "\n".join(
            [
                f"<|start_header_id|>user<|end_header_id|>{entry['question']}<|eot_id|>\n"
                f"<|start_header_id|>assistant<|end_header_id|>{entry['answer']}<|eot_id|>\n"
                for entry in self.history
            ]
        )

    def clear(self):
        self.history = []
