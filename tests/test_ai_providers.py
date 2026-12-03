import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_providers.base import ProviderError, _LoopbackRedirectHandler, validate_base_url
from ai_providers.lm_studio import LMStudioProvider
from ai_providers import model_manager
from ai_providers.ollama import OllamaProvider
from config.ai_settings import default_settings, load_settings, save_settings, validate_settings
from cord1 import ChatHandler


class ProviderTests(unittest.TestCase):
    def test_existing_chat_requests_default_to_ollama(self):
        provider, model, messages = ChatHandler._validate_chat_request({
            "model": "qwen3:4b",
            "messages": [{"role": "user", "content": "Hello"}],
        })

        self.assertEqual(provider, "ollama")
        self.assertEqual(model, "qwen3:4b")
        self.assertEqual(messages[0]["role"], "user")

    def test_chat_validation_rejects_unknown_provider(self):
        with self.assertRaisesRegex(ValueError, "Choose Ollama"):
            ChatHandler._validate_chat_request({
                "provider": "unknown",
                "model": "qwen3:4b",
                "messages": [{"role": "user", "content": "Hello"}],
            })

    def test_ollama_model_metadata_is_normalized(self):
        provider = OllamaProvider("http://127.0.0.1:11434")
        response = {
            "models": [{
                "name": "qwen3:4b",
                "model": "qwen3:4b",
                "size": 2_500_000_000,
                "modified_at": "2026-12-01T10:00:00Z",
                "details": {
                    "family": "qwen3",
                    "families": ["qwen3"],
                    "parameter_size": "4.0B",
                    "quantization_level": "Q4_K_M",
                },
            }],
        }
        with patch.object(provider, "_json_request", return_value=response):
            models = provider.list_models()

        self.assertEqual(models[0]["id"], "qwen3:4b")
        self.assertEqual(models[0]["metadata"]["family"], "qwen3")
        self.assertEqual(models[0]["metadata"]["parameter_size"], "4.0B")
        self.assertEqual(models[0]["metadata"]["quantization"], "Q4_K_M")

    def test_lm_studio_lists_only_server_available_models(self):
        provider = LMStudioProvider("http://localhost:1234/v1")
        with patch.object(
            provider,
            "_json_request",
            return_value={"data": [{"id": "local-model", "object": "model", "owned_by": "lmstudio"}]},
        ):
            models = provider.list_models()

        self.assertEqual([model["id"] for model in models], ["local-model"])
        self.assertEqual(models[0]["metadata"]["owned_by"], "lmstudio")

    def test_lm_studio_streams_openai_compatible_content(self):
        provider = LMStudioProvider("http://127.0.0.1:1234/v1")
        packets = (
            b'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\n'
            b'data: {"choices":[{"delta":{"content":" there"}}]}\n\n'
            b"data: [DONE]\n"
        )
        with patch.object(provider, "_open", return_value=io.BytesIO(packets)):
            self.assertEqual(
                list(provider.stream_chat("local-model", [{"role": "user", "content": "Hi"}])),
                ["Hello", " there"],
            )

    def test_ollama_streams_ndjson_content(self):
        provider = OllamaProvider("http://127.0.0.1:11434")
        packets = b'{"message":{"content":"Ready"}}\n'
        with patch.object(provider, "_open", return_value=io.BytesIO(packets)):
            self.assertEqual(
                list(provider.stream_chat("qwen3:4b", [{"role": "user", "content": "Hi"}])),
                ["Ready"],
            )

    def test_provider_errors_are_reported(self):
        provider = OllamaProvider("http://127.0.0.1:11434")
        packets = b'{"error":"model not found"}\n'
        with patch.object(provider, "_open", return_value=io.BytesIO(packets)):
            with self.assertRaisesRegex(ProviderError, "model not found"):
                list(provider.stream_chat("missing", [{"role": "user", "content": "Hi"}]))

    def test_stream_read_timeouts_are_reported_as_provider_errors(self):
        class TimedOutResponse(io.BytesIO):
            def __iter__(self):
                return self

            def __next__(self):
                raise TimeoutError("provider stopped responding")

        provider = OllamaProvider("http://127.0.0.1:11434")
        with patch.object(provider, "_open", return_value=TimedOutResponse()):
            with self.assertRaisesRegex(ProviderError, "stream failed"):
                list(provider.stream_chat("qwen3:4b", [{"role": "user", "content": "Hi"}]))

    def test_api_urls_are_restricted_to_loopback(self):
        self.assertEqual(
            validate_base_url("http://localhost:1234/v1", "LM Studio"),
            "http://localhost:1234/v1",
        )
        for value in ("https://localhost:1234", "http://example.com:1234", "file:///tmp/api"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_base_url(value, "LM Studio")

    def test_provider_redirects_cannot_leave_loopback(self):
        handler = _LoopbackRedirectHandler()
        request = type("Request", (), {})()
        with self.assertRaisesRegex(ProviderError, "redirect outside"):
            handler.redirect_request(
                request,
                None,
                302,
                "Found",
                {},
                "http://example.com/collect",
            )

    def test_lm_studio_cli_path_counts_as_installed(self):
        with tempfile.TemporaryDirectory() as directory:
            cli_path = Path(directory) / ".lmstudio" / "bin" / "lms.exe"
            cli_path.parent.mkdir(parents=True)
            cli_path.touch()
            with (
                patch.object(Path, "home", return_value=Path(directory)),
                patch.object(model_manager.shutil, "which", return_value=None),
                patch.object(model_manager, "_process_is_running", return_value=False),
            ):
                self.assertTrue(model_manager.is_installed("lm_studio"))

    def test_settings_validation_preserves_other_provider_url(self):
        defaults = default_settings()
        settings = validate_settings(
            {
                "provider": "lm_studio",
                "model": "local-model",
                "base_urls": {"lm_studio": "http://localhost:1234/v1"},
            },
            defaults,
        )

        self.assertEqual(settings["provider"], "lm_studio")
        self.assertEqual(settings["model"], "local-model")
        self.assertEqual(settings["base_urls"]["ollama"], defaults["base_urls"]["ollama"])

    def test_settings_reject_non_loopback_provider_urls(self):
        with self.assertRaisesRegex(ValueError, "this computer"):
            validate_settings(
                {"base_urls": {"ollama": "http://example.com:11434"}},
                default_settings(),
            )

    def test_saved_settings_are_persisted_without_losing_provider_urls(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ai_settings.json"
            with patch("config.ai_settings.SETTINGS_FILE", path):
                settings = save_settings(
                    {
                        "provider": "lm_studio",
                        "model": "local-model",
                        "base_urls": {"lm_studio": "http://localhost:1234/v1"},
                    },
                    default_settings(),
                )
                restored = load_settings()

        self.assertEqual(restored, settings)


if __name__ == "__main__":
    unittest.main()
