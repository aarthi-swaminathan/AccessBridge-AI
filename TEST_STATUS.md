# Validation status (2026-12-19, Windows 11, CPU-only laptop, Ollama `qwen2.5:1.5b`)

| Layer | Command | Result |
|---|---|---|
| Mock unit + orchestration + API/CLI tests | `python -m unittest discover -s tests -t .` | **43 run, all pass** (3 live tests skipped without `ACCESSBRIDGE_LIVE=1`) |
| Live Ollama integration tests | `ACCESSBRIDGE_LIVE=1 python -m unittest tests.live.test_live_ollama -v` | **3/3 pass** (≈95 s) |
| Real Chrome extension E2E (Playwright Chromium, live model) | `python tests/e2e/run_extension_e2e.py` | **PASS**: audit 51 s → same-thread follow-up with `compare_audits` 49 s → new conversation (assist) 18 s; History, Insights and dashboard checked; video in `docs/video/` |
| Live demo scenarios | `python scripts/run_live_demos.py` | **7/7 completed** (`docs/logs/SUMMARY.md`) |

## Bugs found and fixed along the way (all reproduced first)
1. **Hallucinated arguments** (`{"page"/"url"/"form": "https://example.com/form"}`): now normalized to `{}` with a logged warning; reproduced live and recovered.
2. **Rejected tool → no recovery**: structured errors with `how_to_fix`; valid-but-noisy args normalized instead of rejected.
3. **Unverified answers repeated after evidence**: rejected answers are no longer kept in the model context.
4. **Stacked corrective messages parroted by the model**: nudges now replace each other.
5. **Follow-ups answered from history without tools**: the request is marked as a new question about the current page, and replayed answers are shortened.
6. **Weak native tool calling**: model-driven text tool-selection fallback (the model names the tool).
7. **Runaway generation → 363 s timeout** on the W3C page: output cap (450 tokens), shorter answers, compact tool results; the same scenario now takes 51–105 s.
8. **Form-centric prompt on non-form pages** (the model invented a form on Wikipedia): general assist instructions.
9. **Tool descriptions steering to `inspect_page` only**: descriptions now say when to use each tool.
10. SQLite connections never closed (Windows file locks), question text not redacted, Thread/Run IDs collapsed on one line in the panel.
11. Windows automation issues: long paths and the virtualized `%LOCALAPPDATA%` broke Playwright Chromium (browsers now in `~/.accessbridge/ms-playwright`), extension pages forbid `eval`, an unread backend pipe froze the server, and port 8765 was already in use (E2E uses its own port).

## Known limitations (honest)
* Tool choice is dynamic. The same request can lead to a different valid tool (e.g. scenario 03 used `inspect_page` in the latest run and `compare_audits` in the previous run and in the E2E run).
* `qwen2.5:1.5b` ignored the Hindi request and answered in English. Use a larger model for translation.
* The 1.5B model occasionally mislabels which field an element ID belongs to; the trace shows the correct evidence.
* Recoveries (`answer_without_evidence`, `empty_response`, `ungrounded_element_ids`) appear in several live logs. They are working as designed and visible in the trace.
* Automated checks do not establish WCAG compliance; axe-core is not bundled.
* Branded Google Chrome 137+ ignores `--load-extension`, so automated tests use Playwright Chromium. In everyday Chrome, use *Load unpacked*.
