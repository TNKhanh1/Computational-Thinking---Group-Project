# ⚡ SmartSchedule — Personal Productivity Assistant for Automated Task & Timetable Scheduling  

Course Project for **Computational Thinking (CS252)** — Class 25A01 - APCS, Faculty of Information Technology, VNUHCM - University of Science (FIT-HCMUS).  
**GitHub Repository:** [https://github.com/TNKhanh1/Computational-Thinking---Group-Project](https://github.com/TNKhanh1/Computational-Thinking---Group-Project)

---

## 1. Team & Member Information

- **Team Name:** Group 03 (*The Seven Dwarfs*)
- **Project Title:** **SmartSchedule** — Personal Productivity Assistant for Automated Task & Timetable Scheduling

| Role | Full Name | Student ID | Email |
| :--- | :--- | :---: | :--- |
| **Leader** | Phạm Đức Minh | `25125028` | `pdminh2523@apcs.fitus.edu.vn` |
| **Thinker 1** | Trần Nguyên Khánh | `25125019` | `tnkhanh2527@apcs.fitus.edu.vn` |
| **Thinker 2** | Hoàng Minh Anh | `25125001` | `hmanh2503@apcs.fitus.edu.vn` |
| **Thinker 3** | Nguyễn Trọng Tiến | `25125037` | `nttien2530@apcs.fitus.edu.vn` |
| **Builder 1** | Lê Tiến Bình | `25125007` | `ltbinh2520@apcs.fitus.edu.vn` |
| **Builder 2** | Lê Minh Nhật | `25125032` | `lmnhat2532@apcs.fitus.edu.vn` |
| **Builder 3** | Nguyễn Nguyễn Gia Bảo | `25125006` | `nngbao2508@apcs.fitus.edu.vn` |

---

## 2. Application Overview

**SmartSchedule** is an intelligent study scheduling web application designed for university students to overcome time underestimation (*Planning Fallacy*), last-minute deadline cramming, and schedule collisions with sleep or fixed classes:

- **Natural Chat-First Interface & Guardrails:** Students interact using everyday natural language in the **Scheduling Assistant** view or the **Live Calendar Copilot** panel next to the **Weekly Schedule** (two independent chat histories), protected by Scope Guard, past-time checks, fixed-event/meal collision detection, and minimum $\ge 6\text{h}$ sleep enforcement.
- **15-Minute Time Grid & 6 Ergonomic Solvers:** Discretizes the planning horizon into `672` slots (7 days) or `1344` slots (14 days) backed by 6 scheduling algorithms (`SCORED_GREEDY`, `HYBRID_ALNS`, `BACKTRACK`, `EDF`, `LST`, `WSPT`), supporting multi-view browsing (`1 / 3 / 5 / 7` days, overnight sleep toggle, Botanical/Light/Dark themes).
- **Biorhythm Personalization, Weekly Review & Cross-Week Calibration:** A 6-question lifestyle quiz and interactive 24-hour energy wave chart align demanding tasks with peak alertness windows, automatically adjust *Planning Fallacy* buffers, and refine category buffers week-over-week via **Weekly Review** and **Actual-Time Check-in** completion logs.
- **Multi-Option Proposals, Manual Workbench & 10-Step Undo:** Generates 1–3 visual schedule options, provides a `2/3–1/3` **Manual Workbench** (15-min drag-and-drop, split/merge tray cells, direct Mini-Chat cell tools, Highlight position locks, soft-relocation rescue), and supports 10-step `Undo` (`Ctrl+Z` / Topbar / Toast).
- **Disruption Local Repair, Overload Triage & Daily Tracking:** Handles sudden schedule disruptions with high-stability local repair, resolves capacity crunches via interactive **Overload Triage (`O1–O4`)**, and tracks daily progress with daily actual-minute check-ins, `+30m` overrun extension, and a collapsible past-task confirmation drawer.
- **Handout Decomposition, `.ics` Sync & Rich Human-Language Exports:** Decomposes `.pdf`, `.md`, and `.txt` assignment handouts into dependency-checked subtask checklists (`Cycle Guard`), imports university `.ics` feeds cleanly, and exports schedules to **styled Excel (`.xlsx`)**, **Weekly Timetable PDF**, **24h Biorhythm Simulation PDF**, **RFC 5545 `.ics`**, `.csv`, and `.json`.

---

## 3. Environment Setup & API Key Configuration

### 3.1. System Requirements
- **Python:** Version **`3.10` or higher** (Python `3.11` or `3.12` recommended), with *Add Python to PATH* enabled.
- Run all commands below from the **project root directory** (`Computational-Thinking---Group-Project/`).

### 3.2. Install Dependencies
- **Option 1 — One-Click Automated Setup (Windows):**
  ```powershell
  .\tools\scripts\setup_env.bat
  ```
- **Option 2 — Manual Terminal Setup (Windows / macOS / Linux):**
  ```powershell
  python -m venv .venv

  # Activate virtual environment on Windows (PowerShell):
  .\.venv\Scripts\Activate.ps1
  # (On macOS / Linux: source .venv/bin/activate)

  pip install -r environments/requirements.txt
  ```

### 3.3. Configure the AI Chatbot API Key
The application supports **Google Gemini** (get a free API key at https://aistudio.google.com/apikey) or **DeepSeek** via **either** of the following two methods:

- **Method A — Paste Directly Inside the Web UI (Recommended):**
  1. Launch the application and open it in your browser (see Section 4 below).
  2. Click the **⚙️** (*Settings* / *Cài đặt*) icon in the top-right corner of the header.
  3. Under **🤖 AI Chatbot (Gemini / DeepSeek)**, select your provider (`Gemini (Google AI Studio)` or `DeepSeek`).
  4. Paste your API key into the input field and click **Lưu Key** (*Save Key*) — the app will validate the key, persist it to `environments/.env`, and activate the AI assistant immediately.

- **Method B — Pre-configure via `environments/.env`:**
  1. Copy `environments/.env.example` to `environments/.env`:
     ```powershell
     Copy-Item environments/.env.example environments/.env
     ```
  2. Open `environments/.env` and fill in your API key:
     ```env
     GEMINI_API_KEY=AIzaSy...
     ```
     *(Or set `DEEPSEEK_API_KEY=sk-...` and `LLM_PROVIDER=deepseek` if using DeepSeek).*

- **Offline Mode (No API Key Required):**
  If both `GEMINI_API_KEY` and `DEEPSEEK_API_KEY` are left blank (default `LLM_PROVIDER=auto`), or if an external API is unavailable/over quota, SmartSchedule automatically falls back to its **deterministic Offline NLP parser**. All scheduling algorithms, constraints, Manual Workbench, `.ics` import/export, Excel/PDF exports, and core Vietnamese chat commands continue working normally without an API key.

---

## 4. How to Run the Application

From the project root directory, launch the web application using one of the two methods below:

- **Option 1 — One-Click Launch on Windows** *(automatically starts the server and opens your browser)*:
  ```powershell
  .\tools\scripts\run_app.bat
  ```

- **Option 2 — Launch via Python Terminal Command** *(Windows / macOS / Linux)*:
  ```powershell
  python -B -m smartschedule.main --serve
  ```

Once the server is running, open your web browser and navigate to:
👉 **`http://127.0.0.1:8000`**

*(By default, the server listens on port `8000`; to use a custom port, pass `--port`, e.g. `python -B -m smartschedule.main --serve --port 8080`).*

---

## 5. Directory Structure Overview

```text
Computational-Thinking---Group-Project/
├── .gitignore                             # Excludes .env secrets, runtime SQLite DB, and cache files
├── README.md                              # Setup, configuration, and execution guide (this file)
│
├── smartschedule/                         # ⭐ CORE APPLICATION PACKAGE
│   ├── main.py                            # FastAPI web server launcher (--serve) & CLI entrypoint
│   ├── core/                              # Domain core: data models, 672/1344-slot time grid, time buffers,
│   │   │                                  #              SQLite persistence, .ics import/export & controller
│   │   └── solvers/                       # 6 scheduling solvers (EDF, LST, WSPT, Backtrack, Greedy, ALNS)
│   ├── nlp/                               # AI Chatbot orchestration, NL parsing & .pdf/.md/.txt decomposition
│   ├── api/                               # FastAPI routes, conversational handlers & biorhythm advisor
│   └── ui/                                # Frontend web interface (HTML, CSS, ES6 JavaScript modules)
│
├── data/                                  # Standard application datasets
│   ├── presets/                           # Sample weekly profiles and .ics schedule templates
│   ├── scenarios/                         # Benchmark test scenarios (T01 – T10)
│   └── calibration/                       # Default duration buffer calibration parameters
│
├── environments/                          # Environment packaging & API key templates
│   ├── requirements.txt                   # Core Python runtime dependencies
│   ├── requirements-nllb.txt              # Optional neural translation dependencies
│   ├── requirements-nlp-extra.txt         # Optional extended NLP utilities
│   ├── pyproject.toml                     # Python package discovery & build configuration
│   └── .env.example                       # Environment template for API keys (GEMINI_API_KEY / DEEPSEEK_API_KEY)
│
├── tests/                                 # Automated UI, architecture, logical, and benchmark test suites
├── tools/                                 # One-click Windows setup/launch scripts (tools/scripts/) & benchmarks
└── v1.0-alpha-plan/
    └── Testing_System/                    # Standalone 4-pillar schedule quality evaluation module
```
