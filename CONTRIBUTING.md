# Contributing

Thanks for your interest in improving the Local AI Control Center. Changes should keep the app local-first, preserve existing chat behavior, and avoid unsafe or cloud-dependent defaults.

## Development setup

1. Install Python 3.10 or later.
2. Create and activate a virtual environment.
3. Install dependencies with `python -m pip install -r requirements.txt`.
4. Run the app locally with `python cord1.py`.
5. Run tests with `python -m unittest discover -s tests -v`.

See the Quick start and architecture sections in [README.md](README.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Pull requests

- Keep changes focused and explain the user-visible behavior they change.
- Add or update tests for behavior changes.
- Preserve type checks, input validation, clear error reporting, and loopback-only provider URLs.
- Do not add code that downloads/deletes models, exposes local APIs publicly, runs arbitrary model-generated commands, or silently sends prompts/documents to a cloud service.
- Update the README or architecture documentation when setup, supported behavior, routes, or data handling changes.
- Do not commit `config/ai_settings.json`, SQLite databases, virtual environments, caches, personal data, or credentials.

## Reporting issues

Include the operating system, Python version, provider and server status, steps to reproduce, and relevant error text. Remove private prompts, document contents, credentials, and other personal data before posting logs.
