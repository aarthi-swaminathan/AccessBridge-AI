# Architecture

```mermaid
flowchart LR
  subgraph Chrome["Chrome extension (Manifest V3)"]
    SP["Side panel<br/>panel.html / panel.js<br/>Run · History · Insights"]
    SW["Service worker<br/>worker.js<br/>scan · 15-min monitor · notifications"]
    SC["worker_scan.js<br/>snapshot: labels, validity flags,<br/>colours, headings, images<br/>(never values or passwords)"]
    SP -- "scan request" --> SW -- "executeScript (authorized tab)" --> SC
  end

  subgraph Backend["Python backend (FastAPI, 127.0.0.1:8765, token-protected)"]
    API["main.py<br/>/runs /threads /stats /report /models"]
    AG["agent.py<br/>iterative tool-calling loop"]
    REG["tools/registry.py<br/>schemas · name/arg validation ·<br/>safe normalization · structured errors"]
    subgraph Tools["LLM-exposed tools (6 groups)"]
      T1["Page Inspector<br/>inspect_page"]
      T2["Accessibility Auditor<br/>audit_accessibility"]
      T3["Form Validator<br/>validate_form"]
      T4["Content Adapter<br/>get_page_content"]
      T5["Report Generator<br/>consolidate_report"]
      T6["Change Monitor<br/>compare_audits"]
    end
    ST[("store.py · SQLite<br/>threads · runs · events<br/>Thread ID / Run ID / Step ID")]
    RD["redact.py"]
    EX["exports.py + report_generator<br/>JSON · CSV · Markdown · HTML/PDF"]
  end

  OL["Ollama (local)<br/>qwen2.5:1.5b default<br/>any tool-capable model"]
  DB["Web dashboard<br/>dashboard.html"]
  CLI["CLI tracker<br/>python -m backend.cli"]

  SP -- "POST /runs (snapshot, mode, question, model)" --> API
  SP -- "poll /runs/{id}?after=n" --> API
  API --> AG
  AG <-- "messages + tool schemas / tool_calls or answer" --> OL
  AG --> REG --> Tools
  AG -- "every step (redacted)" --> RD --> ST
  API --> ST
  DB --> API
  CLI --> ST
  API --> EX
```

## One run, step by step

```mermaid
sequenceDiagram
  participant U as User (side panel)
  participant A as Agent loop
  participant L as Ollama LLM
  participant T as Tool registry
  participant S as SQLite store
  U->>A: question + page snapshot (Thread ID, new Run ID)
  A->>S: run_started
  loop until final answer (max 6 tool turns)
    A->>S: llm_call (full sanitized conversation)
    A->>L: system + earlier runs + request + all tool calls/results so far
    L-->>A: tool_calls or text
    A->>S: llm_response (content, tool calls, token usage, duration)
    alt tool call
      A->>T: validate name, normalize args (drop hallucinated "url"/"page")
      T-->>A: result or structured error {error_code, message, how_to_fix}
      A->>S: tool_call (original + normalized args), tool_result
    else text without evidence / empty / ungrounded IDs
      A->>S: recovery
      A->>L: corrective instruction (bounded retries)
    end
  end
  opt stuck (repeats, iteration limit)
    A->>L: final synthesis call with NO tools offered
  end
  A->>S: final_answer + grounding check, run completed/failed
  U->>S: trace shown live; JSON / CSV / Markdown / PDF export
```

## Separation of concerns

| Layer | Files | LLM-callable? |
|---|---|---|
| Tool functions (6 groups) | `backend/tools/*.py` | **Yes**, via the registry only |
| Internal helpers (contrast math, `run_audit`, `fields`, `looks_like_injection`, exports) | same modules | No |
| Orchestration | `backend/agent.py` | — |
| LLM client | `backend/llm.py` | — |
| Sessions, IDs, persistence, analytics | `backend/store.py` | No |
| Redaction | `backend/redact.py` | No |
| API / dashboard / CLI | `backend/main.py`, `dashboard.html`, `cli.py` | No |

## Safety design
* Tools take **no target URL**. A hallucinated `url`/`page`/`form` argument is dropped and logged; nothing is fetched.
* Snapshot excludes password fields, hidden inputs, typed values, cookies and query strings.
* Webpage text is labelled untrusted; `get_page_content` removes text that looks like prompt injection and reports it.
* Final answers are checked: element IDs not present in tool results trigger a rewrite request.
* No auto-fill, no form submission. The local API needs a random token stored in `~/.accessbridge/token`.
* `think` is disabled for thinking-capable models and provider thinking fields are dropped: no private chain-of-thought is stored.
