"""
Author: Donal Fahy
Contributing:
"""

import os
from datetime import datetime

class FileManager:
    """
    This class handles the chat history file.
    """

    def __init__(self, chat_archive_path, chat_history_file):
        # self.chat_archive_path = os.path.abspath(chat_archive_path)
        self.chat_archive_path = chat_archive_path
        self.chat_history_file = chat_history_file
        os.makedirs(self.chat_archive_path, exist_ok=True)
        self.file_path = os.path.join(chat_archive_path, chat_history_file)

    def save_output(self, text):
        with open(self.file_path, "a", encoding="utf-8") as file:
            file.write(text + "\n")

    def save_chat(self, user_input, response_text):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(self.file_path, "a", encoding="utf-8") as file:
            file.write(f"{timestamp}\nUSER:\n{user_input}\n")
            file.write(f"ASSISTANT:\n{response_text}\n")
            file.write("-" * 40 + "\n")

    def read_log(self):
        with open(self.file_path, "r", encoding="utf-8") as file:
            return file.read()

    def delete(self):
        """
        Deletes the chat log file.
        User will get a success message even if the file does not exist.
        """
        if os.path.exists(self.file_path):
            os.remove(self.file_path)

    def archive(self):
        """
        Archives the chat log file by appending a number to the filename.
        """
        if os.path.exists(self.file_path):
            base, extension = os.path.splitext(self.file_path)
            archive_number = 1
            while True:
                archive_filename = f"{base}_{archive_number}{extension}"
                if not os.path.exists(archive_filename):
                    os.rename(self.file_path, archive_filename)
                    break
                archive_number += 1

    def list_archives(self):
        """
        List existing archives.
        """
        base, extension = os.path.splitext(self.chat_history_file)
        archive_files = []
        for file in os.listdir(self.chat_archive_path):
            if file.startswith(base + "_") and file.endswith(extension):
                archive_files.append(file)
        return archive_files

    def unarchive(self, archive_filename):
        """
        Unarchive a file from the list to be the current log.
        """
        target_path = os.path.join(self.chat_archive_path, archive_filename)
        if os.path.exists(self.file_path):
            return f"'{self.chat_history_file}' already exists. Archive or delete it first."
        try:
            os.rename(target_path, self.file_path)
            return f"File is now current log."
        except Exception as e:
            return f"Failed to unarchive: {str(e)}"
