# AccessBridge AI: agentic accessibility assistant for Chrome (EAG V4 · Assignment 3)

**Technology should adapt to people, not the other way around.**

## 🎥 Demo video
**YouTube:** [Watch the demo](YOUTUBE_LINK_HERE) <!-- replace YOUTUBE_LINK_HERE with your YouTube URL -->

Captioned recording of the live extension (in this repo): [`docs/video/accessbridge_assignment_demo.webm`](docs/video/accessbridge_assignment_demo.webm)

## ✅ Assignment 3 checklist
| Requirement | How AccessBridge meets it |
|---|---|
| Agentic AI Chrome plugin | MV3 side-panel extension (`extension/`) + local agent backend (`backend/`) with Ollama |
| A task an LLM cannot do alone | The LLM can't see your page, compute WCAG contrast ratios, read form validity or compare audits; the tools do |
| LLM called multiple times in a loop | `backend/agent.py`: LLM → tool calls → tool results → LLM … until a grounded answer (max 6 tool turns) |
| Every query carries all past interaction | Each LLM call gets the system prompt, request, all earlier tool calls and results, and earlier runs of the same thread |
| Reasoning chain shown (not just the answer) | Live *Agent trace* in the side panel: every LLM call, tool call (original + normalized args) and tool result |
| At least 3 custom tools | 6 tools: `inspect_page`, `audit_accessibility`, `validate_form`, `get_page_content`, `consolidate_report`, `compare_audits` |
| Clear names, described schemas, helpful errors | Typed JSON schemas with descriptions; errors return `error_code`, `message` and `how_to_fix` |
| Logs | Thread/Run/Step IDs in SQLite, visible in the panel, dashboard and CLI; real logs in [`docs/logs/`](docs/logs/) |
| README lists the tools used in each demo | See [Demonstrations](#demonstrations-and-the-tools-they-use) |

Full rubric mapping with evidence: [`docs/RUBRIC.md`](docs/RUBRIC.md).

AccessBridge is a Chrome side-panel extension backed by a local agent (FastAPI + Ollama).
* **Assist mode** helps people understand a webpage and fill in its form: which fields are required, what is still missing, accepted file types, plain-language and translated explanations, and read-aloud.
* **Audit mode** helps developers find accessibility barriers: missing labels, WCAG contrast ratios, keyboard traps, missing alt text, heading order and page language. It can also compare audits over time.

An LLM alone cannot see your page, compute contrast ratios or know which required field is still empty, so it would guess. AccessBridge gives it **six custom tools** and lets the model decide which ones to call, in a loop, until it can answer from real evidence.

## How the agent works
1. The side panel captures a snapshot of the current tab: labels, validity flags, colours and headings. It **never** captures typed values or password fields.
2. `backend/agent.py` sends the model the system rules, earlier runs of this conversation (with their real tool calls and results), the request and the tool schemas.
3. The model returns tool calls. The registry validates the name, **normalizes the arguments** (e.g. drops a hallucinated `"url"`) and runs deterministic code. The result goes back to the model as a `tool` message.
4. Repeat (max 6 tool turns) until the model writes an answer. The answer must be based on successful tool results, and any element IDs it cites must exist in those results.
5. Every step is stored in SQLite with a **Thread ID / Run ID / Step ID** and shown live in the panel, the dashboard and the CLI.

Architecture diagrams: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Tools (6 groups, all custom)

| Tool (LLM-callable) | Group | What deterministic code does | Modes |
|---|---|---|---|
| `inspect_page(section?)` | Page Inspector | Title, language, form fields (label, type, required, accepted files), buttons, headings | assist, audit |
| `audit_accessibility(checks?)` | Accessibility Auditor | Accessible names, **WCAG contrast ratio**, keyboard reachability, alt text, heading hierarchy, `lang`/title | audit |
| `validate_form()` | Form Validator | Required-but-empty, invalid and format errors (native validity), type-vs-label mismatches, document upload rules | assist, audit |
| `get_page_content(max_items?)` | Content Adapter | Visible instructions for simplification/translation; **filters prompt-injection-like text** | assist |
| `consolidate_report()` | Report Generator | Groups this run's verified findings by category and severity | audit |
| `compare_audits()` | Change Monitor | Diffs the current audit against the previous audit of the same site in this thread | audit |

Every tool has a typed, described JSON schema (`additionalProperties: false`). Errors look like `{"status":"error","error_code":"invalid_argument","message":"…","how_to_fix":"…"}` so the model can recover. Read-aloud (browser speech), scheduling (extension alarms), exports, IDs, logging and storage are deliberately **not** LLM tools.

## Demonstrations and the tools they use

| Demo | Page | Tools the model chose (live run) | Log |
|---|---|---|---|
| Explain a form | fictional demo form | `get_page_content` | [`01_demo_form_assist`](docs/logs/01_demo_form_assist.md) |
| Accessibility audit | fictional demo form | `audit_accessibility` | [`02_demo_form_audit`](docs/logs/02_demo_form_audit.md) |
| Change monitoring (same thread) | fixed demo form | `inspect_page` in the latest run (an earlier run chose `compare_audits`: 4 → 0 issues; the E2E run below also chose `compare_audits`) | [`03_demo_form_fixed_compare`](docs/logs/03_demo_form_fixed_compare.md) |
| Audit a real "inaccessible" site | W3C BAD *before* | `audit_accessibility` | [`04_w3c_bad_before_audit`](docs/logs/04_w3c_bad_before_audit.md) |
| Compare with the repaired site | W3C BAD *after* | `compare_audits` | [`05_w3c_bad_after_compare`](docs/logs/05_w3c_bad_after_compare.md) |
| Educational page (Hindi requested) | Wikipedia: Photosynthesis | `get_page_content` (answered in English, see limitations) | [`06_education_assist_hindi`](docs/logs/06_education_assist_hindi.md) |
| Technical documentation audit | Python tutorial | `audit_accessibility` | [`07_docs_audit`](docs/logs/07_docs_audit.md) |
| **Real extension, end to end (with video)** | demo form in Chromium | `audit_accessibility` → `compare_audits` → `inspect_page` + `get_page_content` + `validate_form` | [`docs/logs/e2e/`](docs/logs/e2e/), [`docs/screenshots/`](docs/screenshots/), [`docs/video/`](docs/video/) |

The full summary table, with tools per run, normalized calls and recoveries, is in [`docs/logs/SUMMARY.md`](docs/logs/SUMMARY.md). **Demo video:** YouTube link at the top of this README. **Captioned recording in the repo:** [`docs/video/accessbridge_assignment_demo.webm`](docs/video/accessbridge_assignment_demo.webm), regenerate with `python scripts/record_demo.py`; scene stills in [`docs/video/frames/`](docs/video/frames/).
Raw E2E test recording: [`docs/video/accessbridge_e2e_side_panel.webm`](docs/video/accessbridge_e2e_side_panel.webm). Video script for your own narrated recording: [`docs/DEMO_SCRIPT.md`](docs/DEMO_SCRIPT.md). Rubric mapping: [`docs/RUBRIC.md`](docs/RUBRIC.md).

## Install on Windows
Requirements: Python 3.10+, [Ollama](https://ollama.com/download), Google Chrome.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```
This creates a virtual environment in `%USERPROFILE%\.accessbridge\venv`, installs requirements and Playwright Chromium (for automation), and runs `ollama pull qwen2.5:1.5b`.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```
This starts the backend on `http://127.0.0.1:8765` and opens a Chromium window with the extension **already loaded and connected** on the demo form. Use `-NoBrowser` to start only the backend, or `-Model qwen3:4b` to change the default model.

**Use it in your everyday Chrome:** open `chrome://extensions`, turn on **Developer mode**, click **Load unpacked** and choose the `extension` folder. Then open a page, click the AccessBridge icon (this authorizes the tab), open *Connection & model*, paste the token from `%USERPROFILE%\.accessbridge\token`, and click **Connect**.

Manual backend start (any OS):
```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8765
```

Configuration (environment variables): `ACCESSBRIDGE_MODEL` (default `qwen2.5:1.5b`), `ACCESSBRIDGE_LLM_TIMEOUT` (180 s), `ACCESSBRIDGE_MAX_ITERATIONS` (6), `ACCESSBRIDGE_NUM_CTX` (8192), `ACCESSBRIDGE_NUM_PREDICT` (450 output tokens), `ACCESSBRIDGE_KEEP_ALIVE` (30m), `ACCESSBRIDGE_DB`, `OLLAMA_URL`. The model can also be chosen per run in the panel. Only tool-capable models are listed.

## Speed
A typical run takes **17–67 s** on a CPU-only laptop with `qwen2.5:1.5b` (live average ≈43 s). Most of that time is the model writing its answer, so AccessBridge:
* caps output at 450 tokens and asks for answers under 150 words (an answer cut at the limit is labelled, and the full findings stay in the trace),
* sends compacted tool results (≤2,500 characters each; lists are shortened with an explicit `_truncated` marker),
* pre-loads the model when the backend starts and keeps it loaded for 30 minutes,
* disables thinking for thinking-capable models.

## Side panel, dashboard, CLI
* **Side panel**: Run (mode, question chips, language, live progress, expandable agent trace, Thread/Run IDs, read-aloud, JSON/CSV/Markdown/PDF export, 15-minute monitoring with notifications), History (searchable), Insights (analytics from real runs).
* **Dashboard**: `http://127.0.0.1:8765/`: conversations, runs, every step with details, analytics, exports.
* **CLI** (same store):
```powershell
python -m backend.cli threads list
python -m backend.cli runs list --status failed
python -m backend.cli search "TH-1234"
python -m backend.cli run show RUN-<id>
python -m backend.cli run logs RUN-<id> --follow
python -m backend.cli run tools RUN-<id>
python -m backend.cli run messages RUN-<id>
python -m backend.cli run errors RUN-<id>
python -m backend.cli run export RUN-<id> --format md --out run.md
python -m backend.cli watch
python -m backend.cli stats
```
History lives in `%USERPROFILE%\.accessbridge\runs.sqlite3`. Older databases are migrated in place, and a backup copy is saved first.

## Tests
```powershell
powershell -ExecutionPolicy Bypass -File scripts\test_all.ps1          # mock-based tests (no LLM)
powershell -ExecutionPolicy Bypass -File scripts\test_all.ps1 -Live    # + live Ollama tests + real-extension E2E
python scripts\run_live_demos.py                                       # regenerate docs/logs with the live model
```
* `tests/test_tools.py`: schemas, normalization, contrast math, audit/validation/compare/report accuracy, real-page snapshots.
* `tests/test_agent.py`: loop and history, dynamic selection, invalid arguments, unknown tools, empty responses, timeouts, tool failures, repeated calls, iteration limit, grounding, thread isolation, Run/Step IDs, redaction. These use a **mock** model.
* `tests/test_api_cli.py`: API, reports, CLI commands and database migration.
* `tests/live/`: real model (`ACCESSBRIDGE_LIVE=1`). `tests/e2e/run_extension_e2e.py`: real extension in Chromium with a real model.

Current results: [`TEST_STATUS.md`](TEST_STATUS.md).

## Privacy and limitations
* Local only: the model runs in Ollama on your computer, and the API needs a random local token. Keep the token and your database private.
* The snapshot excludes password fields, hidden inputs, typed values, cookies and query strings. Logs redact emails, phone-like numbers and secrets. AccessBridge never fills in or submits forms.
* Webpage text is treated as untrusted. Tools cannot open URLs, so a hallucinated URL is dropped, logged and never fetched.
* Automated checks are heuristics on the visible top frame. They **do not establish WCAG compliance**: shadow DOM, iframes, dynamic states, real keyboard traversal and screen-reader behaviour need manual testing. axe-core is not bundled.
* A 1.5B model is fast but imperfect. It sometimes mislabels which field an ID belongs to, and in our live run it **ignored the Hindi request and answered in English**. For translation, pick a larger model in the selector (e.g. `llama3.2:latest`). The trace always shows the underlying evidence. Larger models (e.g. `qwen3:4b`) are selectable but slow on CPU-only machines.
* Branded Google Chrome 137+ ignores `--load-extension`, so automation uses Playwright's Chromium. Manual use in Chrome works through *Load unpacked*.
