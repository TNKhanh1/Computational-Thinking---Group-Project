# SmartSchedule — Project Environments & Packaging Configuration (`environments/`)

This folder groups all repository-level Python dependency manifests, packaging/pytest configuration, and environment variable templates.

---

## Contents & Purpose

| File | Category | Purpose & How to Use It |
| :--- | :--- | :--- |
| **[`requirements.txt`](requirements.txt)** | Python Runtime Environment | Core runtime dependencies (`fastapi`, `uvicorn`, `pydantic`, `httpx`, `python-dateutil`, `pytest`, `PyYAML`, `pypdf`, `google-genai`, `python-dotenv`). Installed via `pip install -r environments/requirements.txt` or `.\tools\scripts\setup_env.bat`. |
| **[`requirements-nllb.txt`](requirements-nllb.txt)** | Optional Offline NLP | Optional local neural translation packages (`ctranslate2`, `sentencepiece`, `huggingface-hub`) separated from core runtime. |
| **[`requirements-nlp-extra.txt`](requirements-nlp-extra.txt)** | Optional NLP Utilities | Extra optional NLP packages separated from core lightweight installation. |
| **[`pyproject.toml`](pyproject.toml)** | Packaging & Pytest Config | Package discovery (`smartschedule*`, `tools*`) and Pytest `pythonpath` settings. |
| **[`.env.example`](.env.example)** | Environment Variables Template | Template for local optional API keys (`GEMINI_API_KEY`, `NL_PARSER_ENGINE`, `GEMINI_MODEL`). Copy to `environments/.env` (gitignored). |

---

## Quick Environment Setup (From Repository Root)

```powershell
# 1. Automated .venv setup & dependency install on Windows
.\tools\scripts\setup_env.bat

# 2. Manual installation
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r environments/requirements.txt

# 3. Enable online Gemini model (optional — offline parser fallback always works)
Copy-Item environments/.env.example environments/.env
# Add your GEMINI_API_KEY=... inside environments/.env

# 4. Run Testing_System v2.1 tests
python -B -m pytest -c environments/pyproject.toml v1.0-alpha-plan/Testing_System/tests -q
```
