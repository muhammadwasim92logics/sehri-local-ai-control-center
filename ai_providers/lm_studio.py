from __future__ import annotations

import json
from typing import Any, Iterator

from ai_providers.base import AIProvider, ProviderError


class LMStudioProvider(AIProvider):
    name = "LM Studio"

    def list_models(self) -> list[dict[str, Any]]:
        response = self._json_request("/models")
        raw_models = response.get("data")
        if raw_models is None:
            raw_models = response.get("models")
        if not isinstance(raw_models, list):
            raise ProviderError("LM Studio returned an invalid model list.")

        models = []
        for item in raw_models:
            if not isinstance(item, dict):
                continue
            model_id = item.get("id")
            if not isinstance(model_id, str) or not model_id:
                continue
            metadata = item.get("metadata") or item.get("meta")
            if not isinstance(metadata, dict):
                metadata = {
                    key: value
                    for key, value in item.items()
                    if key not in {"id", "object"}
                }
            models.append({
                "id": model_id,
                "name": item.get("name") or model_id,
                "status": "available",
                "metadata": metadata,
            })
        return models

    def stream_chat(self, model: str, messages: list[dict[str, str]]) -> Iterator[str]:
        payload = {"model": model, "messages": messages, "stream": True}
        for line in self._stream_lines("/chat/completions", payload):
            line = line.strip()
            if not line or line.startswith(b":"):
                continue
            if line.startswith(b"data:"):
                line = line[5:].strip()
            if line == b"[DONE]":
                break
            try:
                packet = json.loads(line.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise ProviderError("LM Studio returned an invalid chat response.") from exc
            if not isinstance(packet, dict):
                raise ProviderError("LM Studio returned an invalid chat response.")
            if packet.get("error"):
                error = packet["error"]
                message = error.get("message", str(error)) if isinstance(error, dict) else str(error)
                raise ProviderError(message)
            choices = packet.get("choices") or []
            if not choices or not isinstance(choices[0], dict):
                continue
            delta = choices[0].get("delta") or {}
            if not isinstance(delta, dict):
                continue
            content = delta.get("content", "")
            if isinstance(content, str) and content:
                yield content
            elif isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and isinstance(part.get("text"), str):
                        yield part["text"]
