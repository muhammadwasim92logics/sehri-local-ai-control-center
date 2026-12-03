from __future__ import annotations

import ipaddress
import json
from abc import ABC, abstractmethod
from typing import Any, Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class ProviderError(RuntimeError):
    pass


class _LoopbackRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            validate_base_url(newurl, "Provider")
        except ValueError as exc:
            raise ProviderError("A local provider attempted to redirect outside this computer.") from exc
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def validate_base_url(value: str, provider_name: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 500:
        raise ValueError(f"Enter a valid {provider_name} API URL.")

    url = value.strip()
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        parsed.port
    except ValueError as exc:
        raise ValueError(f"Enter a valid {provider_name} API URL.") from exc

    if (
        parsed.scheme != "http"
        or not hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError(f"{provider_name} must use a local HTTP API URL.")

    is_localhost = hostname.lower() == "localhost"
    try:
        is_loopback = ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        is_loopback = False

    if not (is_localhost or is_loopback):
        raise ValueError(f"{provider_name} API URLs must point to this computer.")

    return url.rstrip("/")


class AIProvider(ABC):
    name = "AI provider"
    timeout = 5

    def __init__(self, base_url: str):
        self.base_url = validate_base_url(base_url, self.name)

    def _open(
        self,
        path: str,
        payload: dict[str, Any] | None = None,
        timeout: int | None = None,
    ):
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            f"{self.base_url}{path}",
            data=body,
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            method="POST" if body is not None else "GET",
        )
        opener = build_opener(ProxyHandler({}), _LoopbackRedirectHandler())
        try:
            return opener.open(request, timeout=timeout or self.timeout)
        except HTTPError as exc:
            detail = exc.read(2048).decode("utf-8", errors="replace").strip()
            message = detail or exc.reason or "The local server returned an error."
            raise ProviderError(f"{self.name} returned HTTP {exc.code}: {message}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", None) or exc
            raise ProviderError(f"Could not connect to {self.name}: {reason}") from exc

    def _json_request(self, path: str) -> dict[str, Any]:
        try:
            with self._open(path) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ProviderError(f"{self.name} returned invalid JSON.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", None) or exc
            raise ProviderError(f"Could not read the {self.name} response: {reason}") from exc
        if not isinstance(result, dict):
            raise ProviderError(f"{self.name} returned an invalid response.")
        return result

    def _stream_lines(self, path: str, payload: dict[str, Any]) -> Iterator[bytes]:
        try:
            with self._open(path, payload, timeout=120) as response:
                yield from response
        except ProviderError:
            raise
        except (URLError, TimeoutError, OSError) as exc:
            reason = getattr(exc, "reason", None) or exc
            raise ProviderError(f"The {self.name} response stream failed: {reason}") from exc

    @abstractmethod
    def list_models(self) -> list[dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def stream_chat(self, model: str, messages: list[dict[str, str]]) -> Iterator[str]:
        raise NotImplementedError
