import base64
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from local_ai import store
from local_ai.documents import decode_upload
from local_ai.service import choose_model, safe_calculate


class LocalAITests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_dir_patch = patch.object(store, "DATA_DIR", Path(self.temp_dir.name))
        self.database_path_patch = patch.object(
            store, "DATABASE_PATH", Path(self.temp_dir.name) / "test.sqlite3"
        )
        self.data_dir_patch.start()
        self.database_path_patch.start()
        store.initialize()

    def tearDown(self):
        self.database_path_patch.stop()
        self.data_dir_patch.stop()
        self.temp_dir.cleanup()

    def test_project_memory_and_document_search_are_persisted(self):
        project = store.create_project({"name": "Research"})
        store.save_memory(project["id"], "Prefer concise summaries.")
        document = store.add_document(
            project["id"],
            "notes.txt",
            "text/plain",
            "Local retrieval keeps private project notes on this computer.",
        )

        self.assertEqual(store.get_memory(project["id"]), "Prefer concise summaries.")
        matches = store.search_documents(project["id"], "private project notes")
        self.assertEqual(matches[0]["source"], "notes.txt")
        self.assertEqual(matches[0]["document_id"], document["id"])
        self.assertTrue(store.delete_document(document["id"]))
        self.assertEqual(store.search_documents(project["id"], "private project notes"), [])

    def test_deleting_project_cascades_to_its_documents(self):
        project = store.create_project({"name": "Temporary"})
        document = store.add_document(project["id"], "a.txt", "text/plain", "some notes")

        self.assertTrue(store.delete_project(project["id"]))
        self.assertIsNone(store.get_document(project["id"], document["id"]))

    def test_auto_selection_honors_project_model_when_available(self):
        statuses = {
            "ollama": {
                "connected": True,
                "models": [{"id": "qwen3:4b", "name": "qwen3:4b", "metadata": {}}],
            },
            "lm_studio": {"connected": False, "models": []},
        }

        selected = choose_model("write code", statuses, "ollama", "qwen3:4b")

        self.assertEqual(selected["provider"], "ollama")
        self.assertEqual(selected["model"], "qwen3:4b")
        self.assertIn("preferred", selected["reason"])

    def test_auto_selection_honors_project_model_without_provider_preference(self):
        statuses = {
            "ollama": {"connected": True, "models": [{"id": "qwen3:4b", "metadata": {}}]},
            "lm_studio": {"connected": True, "models": [{"id": "local-model", "metadata": {}}]},
        }

        selected = choose_model("general question", statuses, "auto", "local-model")

        self.assertEqual(selected["provider"], "lm_studio")
        self.assertEqual(selected["model"], "local-model")
        self.assertIn("preferred", selected["reason"])

    def test_safe_calculator_rejects_non_arithmetic_expressions(self):
        self.assertEqual(safe_calculate("(24 * 5) / 3"), 40)
        with self.assertRaisesRegex(ValueError, "Only numbers"):
            safe_calculate("__import__('os').system('whoami')")

    def test_document_extraction_ignores_html_scripts(self):
        encoded = base64.b64encode(
            b"<html><body><p>Visible note</p><script>hidden secret</script></body></html>"
        ).decode("ascii")

        name, media_type, text = decode_upload({"name": "notes.html", "data": encoded})

        self.assertEqual(name, "notes.html")
        self.assertEqual(media_type, "text/html")
        self.assertIn("Visible note", text)
        self.assertNotIn("hidden secret", text)

    def test_document_upload_rejects_unsupported_extensions(self):
        with self.assertRaisesRegex(ValueError, "Supported file types"):
            decode_upload({"name": "payload.exe", "data": base64.b64encode(b"text").decode("ascii")})


if __name__ == "__main__":
    unittest.main()
