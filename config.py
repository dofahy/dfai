"""
Author: Donal Fahy
Contributing:
"""

import logging
from logging.handlers import RotatingFileHandler
from dotenv import dotenv_values
from llm_client import LLMClient
from chat_memory import ChatMemory
from file_manager import FileManager
from web_scraper import WebScraper

# Initialise modules here with any config (.env) they need.


# Create a logger object
logger = logging.getLogger()
logger.setLevel(logging.WARNING)  # Set global log level

# Clear any existing handlers to avoid duplicates in dev
if logger.hasHandlers():
    logger.handlers.clear()

# Rotating file handler: 5 MB per file, 2 backup files
file_handler = RotatingFileHandler("app.log", maxBytes=5 * 1024 * 1024, backupCount=2)
file_handler.setFormatter(
    logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
)

# Stream handler for console output
stream_handler = logging.StreamHandler()
stream_handler.setFormatter(logging.Formatter("%(levelname)s - %(message)s"))

# Attach handlers
logger.addHandler(file_handler)
logger.addHandler(stream_handler)


config = dotenv_values()

production = config["production"]

if production == "true":
    # Suppress the built-in server
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    logging.getLogger("flask.app").setLevel(logging.ERROR)

llm_client = LLMClient(
    compartment_id=config["compartment_id"],
    endpoint=config["endpoint"],
    config_ai=config["dfai_conf"],
    model_id=config["model_id"],
)

chat_memory = ChatMemory()

file_manager = FileManager(
    chat_archive_path=config["chat_archive_path"],
    chat_history_file=config["chat_history_file"],
)

web_scraper = WebScraper()
