# Demonstration use cases and video script (≈5 minutes)

A captioned, unnarrated recording that walks through every assignment criterion with the live model is [`docs/video/accessbridge_assignment_demo.webm`](video/accessbridge_assignment_demo.webm) (`python scripts/record_demo.py`). Add your voice-over with the script below, or record your own. Use the script below for a narrated recording.

**Setup before recording:** Ollama running, `scripts\start.ps1` started (or backend + extension loaded in Chrome), the side panel open on `http://127.0.0.1:8765/demo`. Use only the fictional demo data.

| # | Time | Show | Say |
|---|---|---|---|
| 1 | 0:00–0:30 | Title slide, then the demo form | "Millions of people struggle with online forms: unclear instructions, missing labels, low contrast. AccessBridge is an agentic Chrome extension that helps people complete forms and helps developers find barriers. It runs fully locally with Ollama." |
| 2 | 0:30–1:00 | Side panel: backend pill **Connected**, model selector (`qwen2.5:1.5b`), Assist/Audit modes | "The LLM can't see the page or calculate contrast. So the agent has six custom tools. It decides which ones to call, in a loop." |
| 3 | 1:00–2:00 | **Assist mode**, question *"What do I need to fill in on https://example.com/form?"* → Scan & run. Expand the trace. | "Watch the trace: LLM call 1 chooses `inspect_page`, `get_page_content` and `validate_form`. The model even sent a hallucinated `form: https://example.com/form` argument. The registry dropped it, logged a warning, and never fetched the URL. Tool results go back to the LLM in call 2, which writes the answer from that evidence." |
| 4 | 2:00–2:20 | Click **Read aloud**; select a larger model (e.g. `llama3.2:latest`) and Hindi/Tamil, then rerun | "Read-aloud uses the browser's speech engine. For other languages, choose a larger model: the 1.5B model often replies in English." |
| 5 | 2:20–3:20 | **Audit mode**: *"Audit this page for accessibility barriers"* | "`audit_accessibility` computes WCAG contrast ratios deterministically (2.32:1 here), finds the unlabelled email field and the custom button that can't be reached with the keyboard. The LLM only interprets. Element IDs in the answer are checked against tool results." |
| 6 | 3:20–3:50 | Open `/demo/fixed` in the tab, ask *"I fixed the form. Compare with my previous audit."* (same conversation) | "Same Thread ID, new Run ID. Earlier tool calls and results are carried into context. The agent calls `compare_audits`, our Change Monitor. Ticking *Recheck every 15 minutes* schedules this automatically and sends a notification when issues change." |
| 7 | 3:50–4:20 | Export **Report / PDF**, **CSV**, **Log (MD)**; History tab search; Insights tab | "Reports and full execution logs export as JSON, CSV, Markdown and PDF. Insights shows analytics computed only from recorded runs." |
| 8 | 4:20–4:45 | Terminal: `python -m backend.cli runs list`, `run show RUN-…`, `run errors RUN-…`, `watch` | "The CLI reads the same SQLite store: every Step ID, LLM input, tool call and recovery attempt." |
| 9 | 4:45–5:00 | `docs/logs/SUMMARY.md` and the E2E screenshots | "All logs in the repo are genuine runs with a local 1.5B model. Automated checks don't certify compliance, and AccessBridge says so in every report." |

## Which tools each demonstration uses

| Demonstration | Tools typically chosen by the model | What the LLM could not do alone |
|---|---|---|
| Assist: explain the form | `inspect_page`, `get_page_content`, `validate_form` | See the page, know which fields are required/empty, read upload restrictions |
| Audit: accessibility barriers | `audit_accessibility` (+ `inspect_page`, `consolidate_report`) | Compute WCAG contrast ratios, check label association, keyboard reachability, heading order |
| Change monitoring | `compare_audits` | Remember and diff structured findings between two page states |
| Education / docs pages | `get_page_content`, `inspect_page`, `audit_accessibility` | Read the real page content instead of guessing |

Tool choice is dynamic, so a particular run may use a different but valid combination. The exact tools used are recorded in each log.
