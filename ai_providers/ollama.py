from __future__ import annotations

import json
from typing import Any, Iterator

from ai_providers.base import AIProvider, ProviderError


class OllamaProvider(AIProvider):
    name = "Ollama"

    def list_models(self) -> list[dict[str, Any]]:
        response = self._json_request("/api/tags")
        raw_models = response.get("models")
        if not isinstance(raw_models, list):
            raise ProviderError("Ollama returned an invalid model list.")

        models = []
        for item in raw_models:
            if not isinstance(item, dict):
                continue
            model_id = item.get("model") or item.get("name")
            if not isinstance(model_id, str) or not model_id:
                continue
            details = item.get("details")
            details = details if isinstance(details, dict) else {}
            models.append({
                "id": model_id,
                "name": item.get("name") or model_id,
                "status": "available",
                "metadata": {
                    "family": details.get("family"),
                    "families": details.get("families"),
                    "parameter_size": details.get("parameter_size"),
                    "quantization": details.get("quantization_level"),
                    "size_bytes": item.get("size"),
                    "modified_at": item.get("modified_at"),
                },
            })
        return models

    def stream_chat(self, model: str, messages: list[dict[str, str]]) -> Iterator[str]:
        payload = {"model": model, "messages": messages, "stream": True, "think": False}
        for line in self._stream_lines("/api/chat", payload):
            if not line.strip():
                continue
            try:
                packet = json.loads(line.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise ProviderError("Ollama returned an invalid chat response.") from exc
            if not isinstance(packet, dict):
                raise ProviderError("Ollama returned an invalid chat response.")
            if packet.get("error"):
                raise ProviderError(str(packet["error"]))
            message = packet.get("message")
            content = message.get("content", "") if isinstance(message, dict) else ""
            if content:
                yield content
