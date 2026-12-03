"""Runtime configuration and platform-specific application paths."""

from __future__ import annotations

import json
import os
import secrets
import tempfile
from pathlib import Path
from typing import Any

from dotenv import dotenv_values
from platformdirs import user_config_dir, user_data_dir

from dfai.llm_client import LLMClient

APP_NAME = "dfai"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = Path(__file__).resolve().parent
CONFIG_DIR = Path(user_config_dir(APP_NAME, appauthor=False))
DATA_DIR = Path(user_data_dir(APP_NAME, appauthor=False))
MIGRATIONS_DIR = PACKAGE_ROOT / "migrations"

DEFAULT_SETTINGS: dict[str, Any] = {
    # Source checkouts default to isolated development storage. Installed wheels
    # default to per-user data storage unless DFAI_ENV explicitly says otherwise.
    "DFAI_ENV": "",
    "INFERENCE_PROVIDER": "canned",
    "CANNED_RESPONSE_FILE": "",
    "OLLAMA_BASE_URL": "http://localhost:11434",
    "OLLAMA_MODEL": "gemma4:12b",
    "OLLAMA_TIMEOUT": "300",
    "compartment_id": "",
    "endpoint": "",
    "config_ai": "",
    "model_id": "",
    "production": "false",
    "DFAI_HOST": "127.0.0.1",
    "DFAI_PORT": "5000",
    "DFAI_DEBUG": "false",
}


def is_source_checkout() -> bool:
    """Return True when this package is running from the repository's src tree."""
    return (PROJECT_ROOT / "pyproject.toml").is_file() and (
        PROJECT_ROOT / "src" / "dfai"
    ).resolve() == PACKAGE_ROOT.resolve()


def is_development_mode(settings: dict[str, Any]) -> bool:
    """Resolve runtime mode, defaulting source checkouts to development."""
    configured_mode = str(settings.get("DFAI_ENV", "")).strip().lower()
    if configured_mode:
        if configured_mode not in {"development", "dev", "production", "prod"}:
            raise ValueError("DFAI_ENV must be 'development' or 'production'.")
        return configured_mode in {"development", "dev"}
    return is_source_checkout()


ADMIN_SETTINGS_KEYS = (
    "INFERENCE_PROVIDER",
    "CANNED_RESPONSE_FILE",
    "OLLAMA_BASE_URL",
    "OLLAMA_MODEL",
    "OLLAMA_TIMEOUT",
    "compartment_id",
    "endpoint",
    "config_ai",
    "model_id",
)


def _atomic_write(path: Path, content: str, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", dir=path.parent, text=True
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file_handle:
            file_handle.write(content)
            file_handle.flush()
            os.fsync(file_handle.fileno())
        try:
            os.chmod(temporary_path, mode)
        except OSError:
            # Windows does not expose POSIX permission semantics.
            pass
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)


def ensure_private_directory(path: Path) -> None:
    """Create an application directory with owner-only permissions where possible."""
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(path, 0o700)
    except OSError:
        # Windows ACLs do not map directly to POSIX mode bits.
        pass


def get_runtime_config_dir(settings: dict[str, Any] | None = None) -> Path:
    """Return isolated workspace config for development or user config in use."""
    resolved_settings = settings or {}
    if is_development_mode(resolved_settings):
        workspace_root = PROJECT_ROOT if is_source_checkout() else Path.cwd()
        return workspace_root / "instance"
    return CONFIG_DIR


def ensure_config_file(config_dir: Path | None = None) -> None:
    """Create the active application configuration file on first launch."""
    active_config_dir = config_dir or CONFIG_DIR
    ensure_private_directory(active_config_dir)
    config_file = active_config_dir / "config.json"
    if config_file.exists():
        return
    _atomic_write(config_file, "{}\n")


def load_settings() -> dict[str, Any]:
    """Load defaults, dotenv, config, then process environment overrides."""
    settings = dict(DEFAULT_SETTINGS)

    # Optional dotenv files provide developer defaults for source checkouts.
    for dotenv_path in (PROJECT_ROOT / ".env", PROJECT_ROOT / "config" / ".env"):
        if dotenv_path.is_file():
            settings.update(
                {
                    key: value
                    for key, value in dotenv_values(dotenv_path).items()
                    if value is not None
                }
            )

    environment_keys = (
        *DEFAULT_SETTINGS,
        "SECRET_KEY",
        "SQLALCHEMY_DATABASE_URI",
        "DFAI_LEGACY_DATABASE",
    )
    for key in environment_keys:
        if key in os.environ:
            settings[key] = os.environ[key]

    # The runtime mode selects a separate workspace config/secret in development
    # and platformdirs config for the installed application.
    runtime_mode = settings.get("DFAI_ENV", "")
    active_config_dir = get_runtime_config_dir(settings)
    ensure_config_file(active_config_dir)
    config_file = active_config_dir / "config.json"
    try:
        user_settings = json.loads(config_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Unable to read dfai configuration: {config_file}") from exc
    if not isinstance(user_settings, dict):
        raise RuntimeError(
            f"dfai configuration must contain a JSON object: {config_file}"
        )
    settings.update(user_settings)

    # Runtime mode and environment variables remain authoritative; they are not
    # switchable from the admin settings page or user config JSON.
    settings["DFAI_ENV"] = runtime_mode
    for key in environment_keys:
        if key in os.environ:
            settings[key] = os.environ[key]

    return settings


def save_admin_settings(
    values: dict[str, str], settings: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Persist editable application settings without altering other config."""
    active_config_dir = get_runtime_config_dir(settings)
    ensure_config_file(active_config_dir)
    config_file = active_config_dir / "config.json"
    try:
        stored = json.loads(config_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Unable to read dfai configuration: {config_file}") from exc
    if not isinstance(stored, dict):
        raise RuntimeError(
            f"dfai configuration must contain a JSON object: {config_file}"
        )
    for key in ADMIN_SETTINGS_KEYS:
        if key in values:
            stored[key] = values[key]

    _atomic_write(config_file, json.dumps(stored, indent=2) + "\n")
    return load_settings()


def get_secret_key(settings: dict[str, Any]) -> str:
    """Return a configured secret key or create a persistent per-user key."""
    configured_key = settings.get("SECRET_KEY")
    if configured_key:
        return str(configured_key)

    config_dir = get_runtime_config_dir(settings)
    secret_key_file = config_dir / "secret.key"
    ensure_private_directory(config_dir)
    try:
        descriptor = os.open(
            secret_key_file,
            os.O_CREAT | os.O_EXCL | os.O_WRONLY,
            0o600,
        )
    except FileExistsError:
        try:
            existing_key = secret_key_file.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise RuntimeError(
                f"Unable to read the dfai secret key at {secret_key_file}"
            ) from exc

        if not existing_key:
            raise RuntimeError(
                f"The dfai secret key file is empty: {secret_key_file}"
            ) from None

        return existing_key
    except OSError as exc:
        raise RuntimeError(
            f"Unable to create the dfai secret key at {secret_key_file}"
        ) from exc

    generated_key = secrets.token_urlsafe(48)
    with os.fdopen(descriptor, "w", encoding="utf-8") as key_file:
        key_file.write(generated_key)
        key_file.write("\n")
        key_file.flush()
        os.fsync(key_file.fileno())
    return generated_key


def make_llm_client(settings: dict[str, Any]) -> LLMClient:
    """Construct the configured inference provider."""
    response_file = settings.get("CANNED_RESPONSE_FILE") or None
    if response_file:
        response_path = Path(str(response_file)).expanduser()
        if not response_path.is_absolute():
            project_candidate = PROJECT_ROOT / response_path
            config_candidate = get_runtime_config_dir(settings) / response_path
            response_path = (
                project_candidate if project_candidate.exists() else config_candidate
            )
        response_file = response_path

    oci_config = settings.get("config_ai") or None
    if oci_config:
        oci_path = Path(str(oci_config)).expanduser()
        if not oci_path.is_absolute():
            developer_candidate = PROJECT_ROOT / oci_path
            oci_path = (
                developer_candidate
                if developer_candidate.is_file()
                else get_runtime_config_dir(settings) / oci_path
            )
        oci_config = str(oci_path)

    try:
        timeout = int(settings.get("OLLAMA_TIMEOUT") or 300)
    except (TypeError, ValueError) as exc:
        raise ValueError("OLLAMA_TIMEOUT must be a valid integer.") from exc

    return LLMClient(
        provider=settings.get("INFERENCE_PROVIDER", "canned"),
        canned_response_file=response_file,
        compartment_id=settings.get("compartment_id") or None,
        endpoint=settings.get("endpoint") or None,
        config_ai=oci_config,
        model_id=settings.get("model_id") or None,
        ollama_base_url=settings.get("OLLAMA_BASE_URL") or "http://localhost:11434",
        ollama_model=settings.get("OLLAMA_MODEL") or "gemma4:12b",
        ollama_timeout=timeout,
    )


def get_runtime_llm_client() -> LLMClient:
    """Get (and lazily create) the inference client for the active Flask app."""
    from flask import current_app

    client = current_app.extensions.get("dfai_llm_client")
    if client is None:
        client = make_llm_client(current_app.extensions["dfai_settings"])
        current_app.extensions["dfai_llm_client"] = client
    return client
