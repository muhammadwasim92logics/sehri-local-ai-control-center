from __future__ import annotations

import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATABASE_PATH = DATA_DIR / "local_ai.sqlite3"
_lock = threading.RLock()


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize() -> None:
    with _lock, _connect() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                instructions TEXT NOT NULL DEFAULT '',
                provider TEXT NOT NULL DEFAULT 'auto',
                model TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS project_memory (
                project_id TEXT PRIMARY KEY REFERENCES projects(id) ON DELETE CASCADE,
                content TEXT NOT NULL DEFAULT '',
                updated_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                media_type TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS activity (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project_id TEXT REFERENCES projects(id) ON DELETE SET NULL,
                kind TEXT NOT NULL,
                detail TEXT NOT NULL,
                created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                provider TEXT NOT NULL,
                model TEXT NOT NULL,
                elapsed_ms INTEGER NOT NULL,
                output_chars INTEGER NOT NULL,
                success INTEGER NOT NULL,
                error TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS arena_results (
                id TEXT PRIMARY KEY,
                prompt TEXT NOT NULL,
                provider_a TEXT NOT NULL,
                model_a TEXT NOT NULL,
                response_a TEXT NOT NULL,
                elapsed_a_ms INTEGER NOT NULL,
                provider_b TEXT NOT NULL,
                model_b TEXT NOT NULL,
                response_b TEXT NOT NULL,
                elapsed_b_ms INTEGER NOT NULL,
                winner TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL
            );
            """
        )


def _project_dict(row: sqlite3.Row) -> dict[str, Any]:
    return dict(row)


def list_projects() -> list[dict[str, Any]]:
    with _lock, _connect() as connection:
        rows = connection.execute(
            """
            SELECT p.*,
                (SELECT COUNT(*) FROM documents d WHERE d.project_id = p.id) AS document_count
            FROM projects p ORDER BY p.updated_at DESC
            """
        ).fetchall()
    return [_project_dict(row) for row in rows]


def get_project(project_id: str) -> dict[str, Any] | None:
    with _lock, _connect() as connection:
        row = connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return _project_dict(row) if row else None


def create_project(payload: dict[str, Any]) -> dict[str, Any]:
    name = payload.get("name")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
        raise ValueError("Project name must be between 1 and 120 characters.")
    description = _limited_text(payload.get("description", ""), "Description", 2000)
    instructions = _limited_text(payload.get("instructions", ""), "Instructions", 8000)
    provider = payload.get("provider", "auto")
    if provider not in {"auto", "ollama", "lm_studio"}:
        raise ValueError("Choose Auto, Ollama, or LM Studio.")
    model = _limited_text(payload.get("model", ""), "Model", 200)
    project_id = str(uuid.uuid4())
    now = int(time.time())
    with _lock, _connect() as connection:
        connection.execute(
            """
            INSERT INTO projects (id, name, description, instructions, provider, model, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (project_id, name.strip(), description, instructions, provider, model, now, now),
        )
        connection.execute(
            "INSERT INTO project_memory (project_id, content, updated_at) VALUES (?, '', ?)",
            (project_id, now),
        )
    return get_project(project_id) or {}


def update_project(project_id: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    current = get_project(project_id)
    if not current:
        return None
    name = payload.get("name", current["name"])
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
        raise ValueError("Project name must be between 1 and 120 characters.")
    provider = payload.get("provider", current["provider"])
    if provider not in {"auto", "ollama", "lm_studio"}:
        raise ValueError("Choose Auto, Ollama, or LM Studio.")
    values = (
        name.strip(),
        _limited_text(payload.get("description", current["description"]), "Description", 2000),
        _limited_text(payload.get("instructions", current["instructions"]), "Instructions", 8000),
        provider,
        _limited_text(payload.get("model", current["model"]), "Model", 200),
        int(time.time()),
        project_id,
    )
    with _lock, _connect() as connection:
        connection.execute(
            """
            UPDATE projects
            SET name = ?, description = ?, instructions = ?, provider = ?, model = ?, updated_at = ?
            WHERE id = ?
            """,
            values,
        )
    return get_project(project_id)


def delete_project(project_id: str) -> bool:
    with _lock, _connect() as connection:
        cursor = connection.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        return cursor.rowcount > 0


def _limited_text(value: Any, label: str, limit: int) -> str:
    if not isinstance(value, str) or len(value) > limit:
        raise ValueError(f"{label} must be {limit} characters or fewer.")
    return value.strip()


def get_memory(project_id: str) -> str:
    with _lock, _connect() as connection:
        row = connection.execute(
            "SELECT content FROM project_memory WHERE project_id = ?", (project_id,)
        ).fetchone()
    return row["content"] if row else ""


def save_memory(project_id: str, content: str) -> str:
    if not isinstance(content, str) or len(content) > 20_000:
        raise ValueError("Project memory must be 20,000 characters or fewer.")
    if not get_project(project_id):
        raise KeyError("Project not found.")
    now = int(time.time())
    with _lock, _connect() as connection:
        connection.execute(
            """
            INSERT INTO project_memory (project_id, content, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(project_id) DO UPDATE SET content = excluded.content, updated_at = excluded.updated_at
            """,
            (project_id, content.strip(), now),
        )
    return content.strip()


def add_document(project_id: str, name: str, media_type: str, content: str) -> dict[str, Any]:
    if not get_project(project_id):
        raise KeyError("Project not found.")
    if not isinstance(name, str) or not name.strip() or len(name) > 255:
        raise ValueError("Choose a valid document filename.")
    if not isinstance(content, str) or not content.strip() or len(content) > 2_000_000:
        raise ValueError("Extracted document text must be between 1 and 2,000,000 characters.")
    document_id = str(uuid.uuid4())
    now = int(time.time())
    with _lock, _connect() as connection:
        connection.execute(
            "INSERT INTO documents (id, project_id, name, media_type, content, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (document_id, project_id, Path(name).name, media_type, content, now),
        )
    log_activity(project_id, "knowledge", f"Indexed local document: {Path(name).name}")
    return {
        "id": document_id,
        "project_id": project_id,
        "name": Path(name).name,
        "media_type": media_type,
        "characters": len(content),
        "created_at": now,
    }


def list_documents(project_id: str) -> list[dict[str, Any]]:
    with _lock, _connect() as connection:
        rows = connection.execute(
            "SELECT id, project_id, name, media_type, length(content) AS characters, created_at FROM documents WHERE project_id = ? ORDER BY created_at DESC",
            (project_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def delete_document(document_id: str) -> bool:
    with _lock, _connect() as connection:
        cursor = connection.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        return cursor.rowcount > 0


def get_document(project_id: str | None, document_id: str) -> dict[str, Any] | None:
    if not project_id:
        return None
    with _lock, _connect() as connection:
        row = connection.execute(
            "SELECT id, project_id, name, media_type, content, created_at FROM documents WHERE project_id = ? AND id = ?",
            (project_id, document_id),
        ).fetchone()
    return dict(row) if row else None


def search_documents(project_id: str, query: str, limit: int = 5) -> list[dict[str, Any]]:
    terms = {term.lower() for term in query.split() if len(term) > 2}
    if not terms:
        return []
    with _lock, _connect() as connection:
        rows = connection.execute(
            "SELECT id, name, content FROM documents WHERE project_id = ?",
            (project_id,),
        ).fetchall()

    matches: list[tuple[int, dict[str, Any]]] = []
    for row in rows:
        content = row["content"]
        chunks = [
            content[start:start + 1000]
            for start in range(0, len(content), 800)
        ]
        for chunk in chunks:
            lowered = chunk.lower()
            score = sum(lowered.count(term) for term in terms)
            if score:
                matches.append((score, {
                    "document_id": row["id"],
                    "source": row["name"],
                    "text": chunk,
                    "score": score,
                }))
    matches.sort(key=lambda result: result[0], reverse=True)
    return [item for _, item in matches[:max(1, min(limit, 10))]]


def log_activity(project_id: str | None, kind: str, detail: str) -> None:
    with _lock, _connect() as connection:
        connection.execute(
            "INSERT INTO activity (project_id, kind, detail, created_at) VALUES (?, ?, ?, ?)",
            (project_id, kind[:40], detail[:1000], int(time.time())),
        )


def list_activity(limit: int = 100) -> list[dict[str, Any]]:
    with _lock, _connect() as connection:
        rows = connection.execute(
            "SELECT id, project_id, kind, detail, created_at FROM activity ORDER BY id DESC LIMIT ?",
            (max(1, min(limit, 500)),),
        ).fetchall()
    return [dict(row) for row in rows]


def record_metric(
    provider: str,
    model: str,
    elapsed_ms: int,
    output_chars: int,
    success: bool,
    error: str = "",
) -> None:
    with _lock, _connect() as connection:
        connection.execute(
            """
            INSERT INTO metrics (provider, model, elapsed_ms, output_chars, success, error, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (provider, model, max(0, elapsed_ms), max(0, output_chars), int(success), error[:1000], int(time.time())),
        )


def get_metrics() -> dict[str, Any]:
    with _lock, _connect() as connection:
        totals = connection.execute(
            """
            SELECT COUNT(*) AS requests,
                COALESCE(AVG(elapsed_ms), 0) AS average_elapsed_ms,
                COALESCE(SUM(success), 0) AS successes,
                COALESCE(SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END), 0) AS errors
            FROM metrics
            """
        ).fetchone()
        models = connection.execute(
            """
            SELECT provider, model, COUNT(*) AS requests,
                ROUND(AVG(elapsed_ms)) AS average_elapsed_ms,
                SUM(success) AS successes,
                SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) AS errors
            FROM metrics GROUP BY provider, model ORDER BY requests DESC
            """
        ).fetchall()
    return {"totals": dict(totals), "models": [dict(row) for row in models]}


def create_arena_result(payload: dict[str, Any]) -> str:
    result_id = str(uuid.uuid4())
    with _lock, _connect() as connection:
        connection.execute(
            """
            INSERT INTO arena_results
            (id, prompt, provider_a, model_a, response_a, elapsed_a_ms,
             provider_b, model_b, response_b, elapsed_b_ms, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result_id,
                payload["prompt"],
                payload["provider_a"],
                payload["model_a"],
                payload["response_a"],
                payload["elapsed_a_ms"],
                payload["provider_b"],
                payload["model_b"],
                payload["response_b"],
                payload["elapsed_b_ms"],
                int(time.time()),
            ),
        )
    return result_id


def rate_arena_result(result_id: str, winner: str) -> bool:
    if winner not in {"a", "b", "tie"}:
        raise ValueError("Choose model A, model B, or a tie.")
    with _lock, _connect() as connection:
        cursor = connection.execute(
            "UPDATE arena_results SET winner = ? WHERE id = ?",
            (winner, result_id),
        )
    return cursor.rowcount > 0


def list_arena_results(limit: int = 50) -> list[dict[str, Any]]:
    with _lock, _connect() as connection:
        rows = connection.execute(
            """
            SELECT id, prompt, provider_a, model_a, response_a, elapsed_a_ms,
                provider_b, model_b, response_b, elapsed_b_ms, winner, created_at
            FROM arena_results ORDER BY created_at DESC LIMIT ?
            """,
            (max(1, min(limit, 100)),),
        ).fetchall()
    return [dict(row) for row in rows]


def project_summary() -> dict[str, int]:
    with _lock, _connect() as connection:
        projects = connection.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        documents = connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        activity = connection.execute("SELECT COUNT(*) FROM activity").fetchone()[0]
        requests_today = connection.execute(
            "SELECT COUNT(*) FROM metrics WHERE created_at >= ?",
            (int(time.time()) - 86400,),
        ).fetchone()[0]
    return {
        "projects": projects,
        "documents": documents,
        "activity": activity,
        "requests_today": requests_today,
    }
