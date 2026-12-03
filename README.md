# Sehri — Local AI Control Center

**A local-first AI workspace for Ollama and LM Studio.** Chat with locally served models, organize work into projects, retrieve passages from private documents, and compare model responses from one responsive interface.

> The current browser title is **Ollama Chat**. “Local AI Control Center” describes the expanded workspace in this repository.

## What it does

- **One chat, two local providers:** use Ollama or LM Studio without changing chat interfaces.
- **Auto or manual model choice:** select an available model yourself or let the local task router choose from connected models.
- **Projects and memory:** keep project descriptions, instructions, preferred models, and user-maintained memory together.
- **Private knowledge retrieval:** index supported files locally, search passages by keywords, and include relevant excerpts in project chats.
- **Explicit, bounded tools:** use a restricted arithmetic calculator, search project documents, or read a selected indexed file.
- **Model arena:** send one prompt to two available local models in sequence, compare their answers, and save a rating.
- **Dashboard and performance:** inspect provider connectivity, recent activity, recorded request latency, and measured RAM.
- **Dark and light themes:** switch themes with the header sun/moon control.

## Screenshots

| Chat | Dashboard |
|---|---|
| ![Chat workspace](Images_and_Work_Guide/01-chat-workspace.png) | ![Local AI dashboard](Images_and_Work_Guide/02-dashboard.png) |

| Projects and knowledge | Safe local tools |
|---|---|
| ![Project memory](Images_and_Work_Guide/03-projects-and-memory.png) | ![Calculator, search, and file reader](Images_and_Work_Guide/05-agents-and-safe-tools.png) |

More screenshots, including the model arena, provider manager, privacy settings, and light theme, are in [Images_and_Work_Guide](Images_and_Work_Guide/). The detailed [project and user guide](Images_and_Work_Guide/guide.txt) explains the screens and workflows.

## Requirements

- Python 3.10 or later.
- Windows or Linux. RAM reporting uses Windows system APIs or Linux `/proc`; macOS resource reporting is not currently implemented.
- At least one local model server:
  - [Ollama](https://ollama.com/) with a model available to its local server.
  - [LM Studio](https://lmstudio.ai/) with its local API server running.
- A modern browser.

The application does not install, download, load, or delete models. Set up models in Ollama or LM Studio separately. LM Studio’s `/v1/models` endpoint reports models available to its running API server, not necessarily every model downloaded to disk.

## Quick start

### Windows PowerShell

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python .\cord1.py
```

### Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python cord1.py
```

Open **http://127.0.0.1:8000**. Start Ollama or LM Studio before using chat, then open **AI model manager** to refresh models, test the connection, choose a provider/model, and save the configuration.

Default provider API addresses:

| Provider | Default local API |
|---|---|
| Ollama | `http://127.0.0.1:11434` |
| LM Studio | `http://127.0.0.1:1234/v1` |

The API base URLs can be configured from the model manager or through `OLLAMA_BASE_URL` and `LM_STUDIO_BASE_URL`. Configured provider URLs must resolve to loopback addresses.

## Using the workspace

1. **Check providers:** open the dashboard or model manager and verify the provider is connected and has models available.
2. **Choose chat mode:** Auto selects a currently available local model using prompt-category heuristics and project preferences. Manual uses the provider and model selected in the model manager.
3. **Create a project:** add project instructions and optional memory. Select the project in the chat composer to provide that context to the model.
4. **Add knowledge:** upload TXT, Markdown, CSV, HTML, DOCX, or PDF files to a project. Files are limited to 5 MB each; extracted text is limited to 2,000,000 characters.
5. **Use tools explicitly:** run calculations, search project documents, and read a chosen file from the Agents & tools page. These are user-triggered actions, not autonomous shell commands.
6. **Compare models:** choose two provider/model pairs in Model arena, submit one prompt, then rate the responses.
7. **Review activity and usage:** the dashboard and Performance page show locally recorded actions and measured request timings.

## How it works

`cord1.py` runs a Python standard-library HTTP server on `127.0.0.1:8000`. It serves the static frontend and exposes JSON APIs plus newline-delimited JSON streaming for chat. Provider adapters in `ai_providers/` normalize model discovery and generation for Ollama and LM Studio. The provider-independent routing, retrieval, safe tools, resource reporting, and persistence live in `local_ai/`.

Project data, documents, activity, model request metrics, and arena comparisons are stored in a local SQLite database. Browser chat history and the theme preference use browser local storage. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the component map, data flows, and API overview.

## Privacy and security

- The web server binds to `127.0.0.1`; provider API URLs are restricted to loopback.
- No cloud model provider or external web search is configured.
- The app does not download/delete models and does not execute model-generated shell commands or arbitrary Python.
- Uploaded documents are extracted and indexed locally. When a user sends a chat using project knowledge, selected excerpts are sent to the configured **local** model server as prompt context.
- Local storage and the SQLite database are not encrypted by this application. Protect the computer and its files as you normally would.
- Do not expose this development server or local model APIs to a public network. The app does not provide user authentication.

## Current limitations

- Document search uses local keyword/lexical matching, not vector embeddings or a vector database.
- LM Studio model discovery reflects models exposed by its running server.
- Performance reporting records request counts and latency; it does not estimate token throughput.
- RAM is measured. CPU/GPU utilization is not reported.
- The model router uses simple task-category heuristics; it is not a benchmark or a guarantee of best-model quality.

## Tests

Run the unit tests from the project root:

```powershell
python -m unittest discover -s tests -v
```

The tests cover provider adapters and URL validation, settings, chat request validation, local routing, safe calculations, document extraction, and SQLite-backed project/knowledge behavior.

## Repository layout

```text
ai_providers/             Ollama and LM Studio adapters and model manager
config/                   AI settings loader and validator
local_ai/                 Projects, SQLite storage, retrieval, tools, resources
web/                      Chat interface, workspace screens, styles
tests/                    Provider and local-AI tests
docs/                     Architecture and contributor documentation
Images_and_Work_Guide/    Screenshots and the detailed project guide
cord1.py                  Local HTTP API server and application entry point
requirements.txt          Python dependencies
```

Runtime settings, SQLite files, Python environments, and caches are intentionally excluded from version control by [.gitignore](.gitignore).

## Repository hygiene and license

Local settings, SQLite files, Python environments, and caches are excluded from version control. Review future changes before pushing to ensure private data is not added.

This repository does not yet include a `LICENSE`. Public visibility does not by itself grant permission to reuse, modify, or redistribute the code. Choose and add a license before inviting others to reuse or contribute to the project.

## Suggested GitHub metadata

- **Repository name:** `sehri-local-ai-control-center`
- **Description:** `Local-first AI chat and workspace for Ollama and LM Studio, with projects, private knowledge retrieval, safe tools, and model comparisons.`
- **Topics:** `sehri`, `local-ai`, `ollama`, `lm-studio`, `llm`, `ai-chatbot`, `python`, `rag`, `local-llm`
