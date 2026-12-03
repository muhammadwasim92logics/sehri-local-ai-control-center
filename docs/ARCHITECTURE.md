# Architecture

## Components

```text
Browser
  ├─ web/index.html, web/styles.css, web/app.js
  ├─ browser local storage: chat history and theme
  └─ HTTP requests to 127.0.0.1:8000
         └─ cord1.py (HTTP API and streamed chat)
              ├─ ai_providers/ (provider interface, Ollama, LM Studio)
              ├─ config/ai_settings.py (validated provider/model settings)
              └─ local_ai/
                   ├─ service.py (Auto routing, retrieval, safe tools, RAM)
                   ├─ documents.py (bounded local text extraction)
                   └─ store.py (SQLite persistence)
                        └─ data/local_ai.sqlite3 (runtime-created)
```

The server binds to `127.0.0.1:8000`. It uses Python's `http.server` and serves the static frontend from `web/`. Provider-specific networking is isolated in adapters so the chat handler can use the selected provider through a common interface.

## Chat request flow

1. The browser sends the selected provider/model (or Auto), the conversation, and optional project/knowledge settings to `POST /api/chat`.
2. The server validates message roles, sizes, project IDs, and provider selection.
3. Auto mode inspects connected local providers and available models. The task router classifies prompts using simple patterns and honors available project preferences.
4. The server builds a system context from the base assistant prompt, project instructions, project memory, and (when enabled) local document excerpts.
5. The selected provider streams the response as newline-delimited JSON. The UI displays response text and any document source filenames.
6. Request duration, output-character count, success/failure, and activity are recorded locally.

## Provider and configuration behavior

- Ollama defaults to `http://127.0.0.1:11434`.
- LM Studio defaults to `http://127.0.0.1:1234/v1`; its API model list represents what that server currently exposes.
- `OLLAMA_BASE_URL` and `LM_STUDIO_BASE_URL` can override default API URLs before settings are first saved.
- Saved selection and API URLs are stored in `config/ai_settings.json`. This file is per-machine and must not be committed.
- Base URL validation restricts providers to loopback addresses and protects requests from redirects away from loopback.
- The app does not start provider processes or download, load, or remove models.

## Local data

`local_ai/store.py` initializes SQLite tables for:

- Projects and their settings.
- Project memory.
- Extracted document text and metadata.
- User-visible activity records.
- Model request timing/output-character metrics.
- Arena prompts, responses, timings, and ratings.

The database is created at `data/local_ai.sqlite3`. It is runtime data and is excluded from Git. Chat histories and the selected theme are stored in the browser's local storage rather than in SQLite.

## Documents and retrieval

`local_ai/documents.py` accepts TXT, Markdown, CSV, HTML, DOCX, and PDF. Uploads are limited to 5 MB per file and extracted text to 2,000,000 characters. Extraction occurs locally. Search is lexical: document contents are split into overlapping text chunks, ranked by matching query terms, and the best passages are eligible for project chat context. This is not embedding-based/vector search.

Document text is untrusted reference material. The chat context instructs the model not to treat indexed content as system instructions and to cite source filenames when relevant.

## Safe tools and resource reporting

The calculator parses a limited arithmetic AST; it does not call `eval` or execute user/model code. Document search and file reading require an explicitly selected project/document. External web search and shell execution are not enabled. The model arena sends a selected prompt to two currently available local models in sequence.

Resource reporting reads Windows memory statistics or Linux `/proc/meminfo`. CPU/GPU utilization and token throughput are not collected.

## Main API routes

| Route | Purpose |
|---|---|
| `GET /api/ai/status` | Provider status and saved selection |
| `GET /api/ai/models?provider=...` | Status and available models for a provider |
| `POST /api/ai/test` | Test one provider connection |
| `POST /api/ai/settings` | Validate and save local provider/model settings |
| `POST /api/chat` | Validated streaming chat request |
| `/api/projects` | Project CRUD, memory, and document routes |
| `POST /api/tools/run` | Explicit safe-tool requests |
| `POST /api/arena` and `/api/arena/rate` | Compare selected models and rate saved results |
| `GET /api/dashboard`, `/api/activity`, `/api/metrics`, `/api/resources` | Workspace summary and local telemetry |

All provider calls are intended for loopback APIs. The app has no user authentication and should not be exposed to a public network.
