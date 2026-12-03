from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from ai_providers.base import validate_base_url


SETTINGS_FILE = Path(__file__).with_name("ai_settings.json")
PROVIDERS = {"ollama", "lm_studio"}


def default_settings() -> dict[str, Any]:
    return {
        "provider": "ollama",
        "model": "",
        "base_urls": {
            "ollama": os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            "lm_studio": os.environ.get("LM_STUDIO_BASE_URL", "http://127.0.0.1:1234/v1"),
        },
    }


def validate_settings(payload: Any, current: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Settings must be a JSON object.")

    settings = current.copy() if current else default_settings()
    settings["base_urls"] = settings["base_urls"].copy()

    provider = payload.get("provider", settings["provider"])
    if not isinstance(provider, str) or provider not in PROVIDERS:
        raise ValueError("Choose Ollama or LM Studio.")
    settings["provider"] = provider

    model = payload.get("model", settings["model"])
    if not isinstance(model, str) or len(model) > 200:
        raise ValueError("Choose a valid model.")
    settings["model"] = model.strip()

    base_urls = payload.get("base_urls", {})
    if not isinstance(base_urls, dict):
        raise ValueError("Provider API URLs must be an object.")
    for name in PROVIDERS:
        if name in base_urls:
            settings["base_urls"][name] = validate_base_url(
                base_urls[name],
                "Ollama" if name == "ollama" else "LM Studio",
            )
        else:
            settings["base_urls"][name] = validate_base_url(
                settings["base_urls"][name],
                "Ollama" if name == "ollama" else "LM Studio",
            )
    return settings


def load_settings() -> dict[str, Any]:
    if not SETTINGS_FILE.exists():
        return validate_settings({})
    try:
        saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not read AI settings from {SETTINGS_FILE}: {exc}") from exc
    return validate_settings(saved, default_settings())


def save_settings(payload: Any, current: dict[str, Any]) -> dict[str, Any]:
    settings = validate_settings(payload, current)
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=SETTINGS_FILE.parent,
            prefix=".ai_settings.",
            suffix=".tmp",
            delete=False,
        ) as temp_file:
            temp_path = temp_file.name
            json.dump(settings, temp_file, indent=2)
            temp_file.write("\n")
        os.replace(temp_path, SETTINGS_FILE)
    except OSError as exc:
        raise RuntimeError(f"Could not save AI settings: {exc}") from exc
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)
    return settings
