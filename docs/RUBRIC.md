# EAG V4 Assignment 3: rubric compliance checklist

| # | Requirement | Where it is met | Evidence |
|---|---|---|---|
| 1 | Working Agentic AI Chrome extension | `extension/` (MV3 side panel + service worker) + `backend/` | `tests/e2e/run_extension_e2e.py` loads the unpacked extension in Chromium and completes live runs; captioned assignment demo `docs/video/accessbridge_assignment_demo.webm` (`scripts/record_demo.py`), screenshots in `docs/screenshots/` |
| 2 | A task an LLM cannot do alone | The model cannot see the user's page, compute WCAG contrast ratios, read validity flags or diff two audits | `audit_accessibility` contrast math (`tests/test_tools.py::test_contrast_math`), live logs show ratios like `2.32:1` coming from the tool |
| 3 | LLM called multiple times in a loop | `backend/agent.py::execute`: up to 6 tool turns + optional synthesis turn | Every live log has ≥2 `llm_call` steps (`docs/logs/SUMMARY.md`) |
| 4 | Each query carries all past interaction | `messages` grows with every assistant tool call and `role: tool` result. Follow-ups replay earlier runs' real tool calls/results (`history_messages`) | `llm_call.messages` in each log holds the complete sanitized conversation; `test_multiple_llm_calls_carry_full_history`, `test_ids_threads_and_isolation` |
| 5 | Show the reasoning chain (tool calls and results) | Side panel *Agent trace* (expandable), progress chips, dashboard step table, CLI `run show` / `run tools` / `run messages` | Screenshots `01_…`–`03_…`, Markdown logs |
| 6 | ≥3 custom tools, different per student | 6 tools in 6 groups: `inspect_page`, `audit_accessibility`, `validate_form`, `get_page_content`, `consolidate_report`, `compare_audits` | `backend/tools/`, `GET /tools` |
| 7 | Clear name, described schema, helpful errors | JSON schemas with typed, described parameters and `additionalProperties:false`. Errors are `{status:error, error_code, message, how_to_fix}` | `tests/test_tools.py::SchemaTests`, `NormalizationTests` |
| 8 | Error handling and recovery | Safe argument normalization, unknown-tool errors listing valid tools, LLM timeout retry, empty-response nudge, no-evidence rejection, ungrounded-ID rewrite, duplicate-call detection, iteration/time/context limits, synthesis fallback | 25 orchestration and parsing tests in `tests/test_agent.py`; live logs show `normalization_warnings` and `recovery` steps |
| 9 | Genuine LLM execution logs | `scripts/run_live_demos.py` → `docs/logs/*.md|json`; E2E → `docs/logs/e2e/` | Real Ollama `qwen2.5:1.5b` runs with token usage and durations |
| 10 | Concise README listing tools per demo | `README.md` § Demonstrations, `docs/DEMO_SCRIPT.md` | — |
| 11 | Keep it simple | Plain FastAPI + SQLite + vanilla JS, no framework | — |

## Prompt-specific requirements

| Requirement | Status |
|---|---|
| Fix qwen3:4b timeout | Root causes addressed: smaller default model, `think` sent only to thinking-capable models, output cap (`num_predict` 450; a runaway answer caused a 363 s timeout on the W3C page, now 51 s), compacted tool results, model pre-loading and `keep_alive`, configurable timeout, one retry with a clear message. A 4B model on CPU can still be slow. Choose it in the model selector if your machine is fast enough |
| Hallucinated `{"page": "https://…"}` argument | Dropped by `normalize_args`, recorded as original vs normalized, never fetched. Reproduced live (`validate_form {"form": "https://example.com/form"}`) and recovered |
| LLM failed to recover after tool rejection | Rejections now return actionable structured errors. Valid-but-noisy args are normalized instead of rejected |
| `agent.py` indentation error | File rewritten and compiled; covered by tests |
| Full LLM message history in logs | `llm_call.messages` (sanitized, redacted) for every call, plus `llm_response` content, tool calls and usage |
| Thread / Run / Step IDs | `TH-…`, `RUN-…`, `STEP-<run8>-NNN`; follow-ups keep the thread; *New conversation* resets it |
| Observability fields | timestamp, mode, model, inputs, outputs, tool names, original + normalized args, results, durations, token usage, errors, recoveries, final response, status |
| Logs in panel, dashboard and CLI | Same SQLite store (`~/.accessbridge/runs.sqlite3`) |
| Privacy | No values or password fields captured; redaction of emails, phone-like numbers and secrets; token-protected local API; no auto-submit; disclaimer on every audit |
| Prompt-injection safeguards | Untrusted-data system rule, injection-pattern filter in `get_page_content`, tools cannot browse |
| Separate mock and live tests | `tests/test_*.py` (mock), `tests/live/` (`ACCESSBRIDGE_LIVE=1`), `tests/e2e/` (real extension) |
| Preserve existing history | Additive migration with automatic backup (`runs.backup-<timestamp>.sqlite3`) |
