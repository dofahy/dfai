# config.py

import os
from pathlib import Path

from dotenv import dotenv_values

from dfai.llm_client import LLMClient
from dfai.web_scraper import WebScraper

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / "config" / ".env"

config = {
    **dotenv_values(ENV_FILE),
    **os.environ,
}

production = (config.get("production") or "false").strip().lower() == "true"

provider = (config.get("INFERENCE_PROVIDER") or "canned").strip().lower()

try:
    ollama_timeout = int(config.get("OLLAMA_TIMEOUT") or 300)
except ValueError as exc:
    raise ValueError("OLLAMA_TIMEOUT must be a valid integer.") from exc


llm_client = LLMClient(
    provider=provider,
    canned_response_file=(config.get("CANNED_RESPONSE_FILE") or None),
    # OCI configuration
    compartment_id=config.get("compartment_id") or None,
    endpoint=config.get("endpoint") or None,
    config_ai=config.get("config_ai") or None,
    model_id=config.get("model_id") or None,
    # Ollama configuration
    ollama_base_url=(config.get("OLLAMA_BASE_URL") or "http://localhost:11434"),
    ollama_model=(config.get("OLLAMA_MODEL") or "gemma4:12b"),
    ollama_timeout=ollama_timeout,
)

web_scraper = WebScraper()
