# SmartSchedule — Project Environments & API Configuration (`environments/`)

This folder groups all repository-level Python dependency manifests, packaging configuration, and API key environment templates.

---

## Contents & Purpose

| File | Category | Purpose & How to Use It |
| :--- | :--- | :--- |
| **[`requirements.txt`](requirements.txt)** | Python Runtime Environment | Core runtime dependencies (`fastapi`, `uvicorn`, `pydantic`, `httpx`, `python-dateutil`, `pytest`, `PyYAML`, `pypdf`, `google-genai`, `python-dotenv`). Installed via `pip install -r environments/requirements.txt` or `.\tools\scripts\setup_env.bat`. |
| **[`requirements-nllb.txt`](requirements-nllb.txt)** | Additional NLP Packages | Optional neural translation packages separated from core runtime. |
| **[`requirements-nlp-extra.txt`](requirements-nlp-extra.txt)** | Extra NLP Utilities | Extra NLP helper packages separated from core installation. |
| **[`pyproject.toml`](pyproject.toml)** | Packaging Configuration | Package discovery (`smartschedule*`, `tools*`) and project configuration. |
| **[`.env.example`](.env.example)** | API Key Template | Template for configuring `GEMINI_API_KEY` or `DEEPSEEK_API_KEY`. Copy to `environments/.env` (gitignored) or set directly via the in-app **⚙️ Settings** menu. |
