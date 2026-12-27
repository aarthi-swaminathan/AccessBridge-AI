# AccessBridge AI — Chrome extension (v2.1.0)

Agentic Web Accessibility Assistant · work in progress

## Session 4: MCP server

The agent now connects to its own MCP server: web page accessibility audits, a local report file (create, read, update, delete), and a Prefab dashboard, with read-only access and human approval for deletes. Tools, setup, tests and logs: **[server/README.md](server/README.md)**.

## Demo video

[Watch the presentation and live demo on YouTube](https://youtu.be/oz-e3ujLyU0): what AccessBridge AI is, how the agent loop and its 7 tools work, a live run on the National Scholarship Portal, and where it is going next.


## Install, no API key required

1. Extract this ZIP to a regular folder on your computer.
2. Open Chrome and enter chrome://extensions/ in the address bar.
3. Enable **Developer mode**.
4. Select **Load unpacked**, then choose the extracted **AccessBridge-AI** folder that contains manifest.json.
5. Pin AccessBridge AI using Chrome's Extensions menu.
6. Open a normal HTTP/HTTPS webpage, click the extension icon, and click **Explain this page**. Choose English or Hindi first.

The extension uses Manifest V3, a Chrome side panel and temporary active-tab access. Version 1.1 uses the tabs permission to identify the selected active website (Chrome may describe this as a browsing-history permission; the extension does not query browsing history). If active-tab access is denied, the panel displays an Allow access to [hostname] button. Click it and approve the Chrome prompt, then click Explain this page again. Only that named website permission is requested. An approved optional website permission may persist until revoked in Chrome extension settings; the extension does not scan pages in the background. Protected browser pages and the Chrome Web Store remain unsupported. This is not a published Chrome Web Store extension.

## Modes

### Local browser mode
Works immediately: a curated bilingual term dictionary, rule-based context classification, form label analysis, caution flags and in-place highlights. It is deterministic, not an LLM. Coverage is intentionally limited. The selected form tools are conditional on visible labelled fields.

### Ollama AI mode (optional)
Select this mode only after installing Ollama and downloading a **local** model. Default model: qwen3:4b; choose any compatible locally downloaded chat model supporting JSON responses.
The agent sends a filtered excerpt to the local Ollama server, asks the LLM to select allowed tools, executes the selected tools, passes their results back to the model, then validates additional proposed terms against visible content. It falls back to local results on Ollama failure.

Windows setup:
- Run 'ollama list' to check installed local models.
- If missing, run 'ollama pull qwen3:4b'.
- Copy the extension ID shown on chrome://extensions/.
- Quit Ollama completely, including its tray process, before starting a configured server.
- In PowerShell (replace YOUR_EXTENSION_ID):

    $env:OLLAMA_ORIGINS = "chrome-extension://YOUR_EXTENSION_ID"
    $env:OLLAMA_NO_CLOUD = "1"
    ollama serve

- Leave that terminal running. In the extension select Ollama AI mode, enter the model name, click Explain this page, and approve the optional permission to contact 127.0.0.1:11434.
- If a previous Ollama server is listening on port 11434, quit it cleanly before running the command above.
- For long inputs, use a model with enough context and memory.
- Do not choose cloud-backed models or use AI mode on confidential/private pages. For privacy, keep Ollama local-only.
- Official documentation: https://docs.ollama.com/faq and https://developer.chrome.com/docs/extensions/reference/api/sidePanel.

## Demo

Use the supplied fictional, read-only practice portal. With Node.js installed:
    
    node demo-server.cjs

Open http://127.0.0.1:8765/ in Chrome. The portal includes educational requirements, form labels and sample warnings; it does not collect or submit data. Pin the extension and run in English, Hindi, and optionally Ollama AI mode.

Additional demo pages can be selected by using public, non-sensitive educational, public-service, or shopping webpages. Chrome internal pages and certain protected sites are unsupported. Form fields whose labels are not visible in webpage text may appear only as side-panel cards.

## Traceability

Agent Trace lists the same run ID for each tool call, tool name, arguments (metadata rather than full page text), timestamp, status, result summary and execution duration. Export JSON for each run. Export stores the run ID as the local conversation ID; it is not an external model-provider thread identifier.

Inspect the exported JSON in PowerShell or terminal (replace the filename):
    
    node inspect-trace.cjs "C:\path\to\accessbridge-RUN_ID.json"

The CLI prints the ordered calls, timing and status and checks the run ID. Each analysis starts a new run. Logs live in the open panel until a new analysis or closing the panel; export before closing.

## Agent workflow

Read page -> Analyse context -> LLM planner (or local planner) -> Dispatch selected tools -> Review results with LLM when enabled -> Validate and merge -> Highlight -> Display.
The LLM planner produces structured JSON. Its allowed tool names are validated locally; the model cannot execute arbitrary code or submit a form.

## Privacy and limitations

- Reads only the explicitly requested active tab; no background page scanning.
- No input field values are read. Visible text can still contain private information; basic redaction is not a guarantee. Avoid confidential pages.
- No changes to form values, no submission, payment, transaction or autonomous navigation.
- Local dictionary mode makes no network request. The optional AI mode contacts only the local server address; ensure the server is using a local model.
- The extension cannot guarantee scam detection, legal/financial/medical accuracy or safety. Warnings are educational.
- The current reader is limited to the main document and a bounded text excerpt; iframes, canvas, images, PDFs, hidden content and some dynamic sites may not be processed.
- Hindi translations are provided for known terms; arbitrary Hindi content requires the optional model.
- The LLM may make errors and prompt-injection defenses are limited; do not rely on it for consequential decisions.
- Tested: Node syntax, local engine rules, manifest parsing, CLI sample, and simulated permission denial / exact-origin grant / analysis flow. Live Chrome interaction and a real Ollama response require testing on the user's computer.

## Files

manifest.json, background.js, engine.js, panel.html, panel.css, panel.js: extension.
demo.html, demo-server.cjs: practice portal.
inspect-trace.cjs: CLI inspection.
test.cjs: local unit checks (run 'node test.cjs'). test-permissions.cjs: mocked Chrome permission-flow test (run 'node test-permissions.cjs').


## What's new in v1.2

- **Risk badge**: green / amber / red banner built from rule checks (no HTTPS on payment or password pages, raw-IP or look-alike addresses, urgency pressure, OTP/PIN requests, guaranteed-reward claims). It lists the reasons and never says a page is safe. Logged as the check_page_risk tool.
- **Simplify this page**: key-point summary (3 or 6 points). Local mode picks the most representative sentences from the page in the page's own language. Ollama mode rewrites them in English or Hindi.
- **Read aloud**: speaker button on every explanation card and the summary, using the browser's built-in speech (Hindi voice must be installed in the operating system). Stop audio button included.
- **Display tools**: page size up to 200%, wider spacing, high contrast, easy-read font, hide sidebars/pop-ups. Applied to the current page only and reset on reload.
- **Saved settings**: language, mode, model, summary length and display options persist in chrome.storage.local on this computer.
- New file features.js. Run 'node test.cjs' for the added checks.

# v2.0 — Agentic AI version

## What the agent does
Open the **Agent** tab, type a question about the page you have open, and click **Run agent**. A local LLM (Ollama) works in a loop of up to 8 turns. Each turn it replies with JSON: either a tool call or a final answer. The extension runs the tool, appends the result to the conversation, and calls the LLM again, so **every query carries all earlier messages** (query, LLM reply, tool call, tool result, next query, ...). The panel shows each Thought, Tool call, Result and Final answer. Tool errors are sent back to the LLM so it can correct itself. **Download conversation log (.md)** saves the full message list for your submission.

## Why an LLM alone is not enough
An LLM cannot see the live page, cannot reliably do date arithmetic or readability maths, and may invent facts about a website. The tools below supply real data and calculations.

## Tools (7 custom functions, all in agent.js / agentcore.js)
| Tool | Arguments | What it returns | Typical error message |
|---|---|---|---|
| get_page_text | max_chars (optional) | page title and visible text (emails and long numbers removed) | page access not granted |
| get_form_fields | none | labelled form fields, type, required | none found (note) |
| list_links | max (optional) | link text and address without query string | - |
| analyse_url | url (required) | host, HTTPS, warning flags | "url must be a full web address starting with http:// or https://..." |
| readability_score | none | Flesch reading ease, grade level (calculated) | "need at least 30 English words..." / English only |
| find_dates | none | dates found with surrounding words | none found (note) |
| days_until | date (required) | days remaining from today (calculated) | "could not read ... as a date. Use YYYY-MM-DD, DD/MM/YYYY or '31 March 2026'" |

The system prompt given to the LLM lists each tool with its description and argument schema. Arguments are validated before a tool runs; wrong or missing arguments produce a helpful error instead of a crash.

## Setup for the agent
Same Ollama setup as above (`OLLAMA_ORIGINS` set to your extension ID, `ollama serve`, a local model such as qwen3:4b). Enter the model name in the Agent tab and approve the permission to contact 127.0.0.1:11434.

## Examples to record (last column filled from the runs saved in logs/)
| Example (button in Agent tab) | Expected tools | Tools my agent actually used |
|---|---|---|
| 1. Address warning signs, reading level, deadlines and days left | analyse_url, get_page_text or readability_score, find_dates, days_until | analyse_url, get_page_text, readability_score, find_dates, days_until x3 (8 LLM turns). Answer: no warning signs; Flesch 37.4, grade 13.6; deadlines in 11, 26 and 42 days. See logs/example1-log.md |
| 2. List form fields and which are sensitive | get_form_fields | get_form_fields (2 LLM turns). The page has no labelled form fields, and the agent said so. See logs/example2-log.md |
| 3. Check where the first 5 links lead | list_links, analyse_url (several times) | list_links, analyse_url x5 (7 LLM turns). No warning signs found. See logs/example3-log.md |

The logs in `logs/` were produced with the local model qwen3:4b (Ollama, CPU only, about 15-40 s per turn) on https://scholarships.gov.in/ using the same panel and agent code. Re-run them in Chrome and replace the files if you want logs from the extension itself.



## What's new in v2.1: works without any AI model

The **Agent** tab no longer needs Ollama. Its **Engine** setting has three choices:

| Engine | What happens | Needs |
|---|---|---|
| Automatic (default) | Uses a local AI model if one is already set up and reachable; otherwise uses the built-in planner. No error, no scary permission prompt. | nothing |
| Built-in planner | A rule-based planner picks tools from keywords in your question (address/safety, reading level, deadlines, form fields, links), runs the same 7 tools and shows the same Thought / Tool call / Result steps, then writes a plain-language answer from the real tool results. | nothing |
| Local AI model (Ollama) | The LLM loop described above. | Ollama + a local model |

The built-in planner has no language model, so its "thoughts" are fixed templates and it cannot handle open-ended questions; the tools and their results are the same real ones. Conversation logs record which engine was used. Everything runs on the user's own computer in every mode.
