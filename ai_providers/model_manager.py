from __future__ import annotations

import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from ai_providers.base import AIProvider, ProviderError
from ai_providers.lm_studio import LMStudioProvider
from ai_providers.ollama import OllamaProvider


PROVIDER_CLASSES: dict[str, type[AIProvider]] = {
    "ollama": OllamaProvider,
    "lm_studio": LMStudioProvider,
}


def create_provider(name: str, base_url: str) -> AIProvider:
    provider_class = PROVIDER_CLASSES.get(name)
    if provider_class is None:
        raise ValueError("Choose Ollama or LM Studio.")
    return provider_class(base_url)


def _process_is_running(process_names: tuple[str, ...]) -> bool:
    try:
        if os.name == "nt":
            result = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"],
                check=False,
                capture_output=True,
                text=True,
                timeout=3,
            )
            processes = result.stdout.lower()
        else:
            result = subprocess.run(
                ["ps", "-A", "-o", "comm="],
                check=False,
                capture_output=True,
                text=True,
                timeout=3,
            )
            processes = result.stdout.lower()
    except (OSError, subprocess.TimeoutExpired):
        return False
    return any(name.lower() in processes for name in process_names)


def is_installed(name: str) -> bool:
    if name == "ollama":
        paths = (
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe",
            Path(os.environ.get("ProgramFiles", "C:\\Program Files")) / "Ollama" / "ollama.exe",
            Path("/usr/local/bin/ollama"),
            Path("/opt/homebrew/bin/ollama"),
            Path("/usr/bin/ollama"),
        )
        return bool(shutil.which("ollama")) or any(path.is_file() for path in paths) or _process_is_running(("ollama",))
    if name == "lm_studio":
        paths = (
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "LM Studio" / "LM Studio.exe",
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "LM Studio" / "LM-Studio.exe",
            Path(os.environ.get("ProgramFiles", "C:\\Program Files")) / "LM Studio" / "LM Studio.exe",
            Path.home() / ".lmstudio" / "bin" / "lms.exe",
        )
        return (
            bool(shutil.which("lms"))
            or any(path.is_file() for path in paths)
            or _process_is_running(("lm studio", "lm-studio", "lmstudio"))
        )
    raise ValueError("Unknown AI provider.")


def inspect_provider(name: str, base_url: str) -> dict[str, Any]:
    installed = is_installed(name)
    try:
        models = create_provider(name, base_url).list_models()
    except (ProviderError, ValueError) as exc:
        return {
            "installed": installed,
            "connected": False,
            "status": "Server not running" if installed else "Disconnected",
            "models": [],
            "error": str(exc),
        }
    return {
        "installed": installed,
        "connected": True,
        "status": "Connected" if models else "No models available",
        "models": models,
        "error": "",
    }


def inspect_providers(settings: dict[str, Any]) -> dict[str, dict[str, Any]]:
    names = tuple(PROVIDER_CLASSES)
    with ThreadPoolExecutor(max_workers=len(names)) as executor:
        futures = {
            name: executor.submit(inspect_provider, name, settings["base_urls"][name])
            for name in names
        }
        return {name: futures[name].result() for name in names}
