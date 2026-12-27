# AccessBridge MCP server (Session 4)

An MCP server for the Session 3 agent (the AccessBridge Chrome extension). The agent can now audit any public web page for accessibility problems, keep the results in a local file, and show them on a dashboard made with [Prefab](https://pypi.org/project/prefab-ui/). Deleting anything needs a human's approval.

## Tools

| Tool | Kind | What it does | Who may call it |
|---|---|---|---|
| `audit_webpage` | Internet | Fetches a public page and runs 18 accessibility checks, a score and a reading level | reader, writer |
| `create_report` | File: create | Saves an audit in `data/reports.json` | writer |
| `read_reports` | File: read | One report, or a list filtered by status or text | reader, writer |
| `update_report` | File: update | Changes status, title or note | writer |
| `delete_report` | File: delete | Asks the owner to approve; deletes nothing itself | writer |
| `show_dashboard` | Prefab UI | Opens the interactive dashboard | reader, writer |

There is also one MCP prompt, `audit_and_show`.

## The one prompt that needs all three

> Audit https://www.cpan.org/ for accessibility, save the report with a one-sentence note about the most serious problem, and show it to me on the dashboard.

The agent calls `audit_webpage`, then `create_report`, then `show_dashboard`, and the dashboard opens in a new tab. Recorded run: [logs/run1-audit-save-dashboard.md](logs/run1-audit-save-dashboard.md).

## The dashboard

- Score ring, severity badges, reading level and the agent's note
- Problems by category (bar chart) and by severity (donut), with a searchable table whose rows open to show how to fix each one
- **What if I fix it?** switches that recalculate the projected score in the browser
- Trends: score of every report, and what was fixed or newly broken between two audits of the same page
- All reports: search, sort, click a row to open it
- Owner only: **Approve / Deny** a pending deletion, and set a report's status

## Set up (Windows PowerShell)

Needs Python 3.11+ and [Ollama](https://ollama.com).

```powershell
cd server
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m a11y_server
```

The first start creates `server/.env` with three random keys and prints the **owner link**. Then:

1. Open the owner link once in Chrome. This signs your browser in as the person who can approve.
2. In `chrome://extensions`, load or reload the repository folder and copy the extension ID.
3. Quit Ollama (tray icon too), then in a second terminal:
   ```powershell
   $env:OLLAMA_ORIGINS = "chrome-extension://YOUR_EXTENSION_ID"
   ollama serve
   ```
   and once: `ollama pull qwen3:4b`
4. In the extension: **Agent** tab, engine **Local AI model (Ollama)**, open **MCP server**, paste `A11Y_WRITER_TOKEN` from `server/.env`, press **Test connection**, and allow access to the local server.
5. Run **Example 4**.

On macOS or Linux use `source .venv/bin/activate`, and `OLLAMA_ORIGINS="chrome-extension://ID" ollama serve`.

## Safety

**Permission** (enforced by the server, not by the prompt)
- Three keys. Reader: look only. Writer: may save and change. Owner: approves in the browser and is rejected by the MCP endpoint, so the agent can never approve itself.
- A reader calling a write tool gets `PERMISSION_DENIED` and the file is not touched.
- `delete_report` queues a request. Only the owner's signed-in page can decide it (HttpOnly, SameSite=Strict cookie, plus an Origin check). A request works once, expires after 10 minutes, and is cancelled if the report changed after it was made.

**Errors** all read `CODE: what happened. Next step: what to do.`, for example
`REPORT_NOT_FOUND: There is no report 'R-0042'. Existing ids: R-0001. Next step: call read_reports with no arguments to list reports, then use an id from that list.`

**Fetching** a URL chosen by a model is risky, so the fetcher allows only http/https, refuses private, local and cloud-metadata addresses (checked at connect time and on every redirect), and limits size (2 MB), time (25 s), redirects (5) and HTML complexity.

**Local server**: listens on 127.0.0.1 only, refuses other Host names and other websites' requests, and cannot be framed. Text from web pages is cleaned before storage, and `{{ }}` is neutralised so Prefab never evaluates it.

**Agent side** (added because the small local model did these things in testing)
- It cannot finish claiming an action it never attempted.
- It cannot change a report other than the one you named, or change anything when you only asked a question.
- If a change failed, the answer starts with `Checked by the agent: ... did NOT succeed`, whatever the model says.

## Tests (no LLM, no internet)

```powershell
pip install -r requirements-dev.txt
python -m pytest            # 96 server contract tests
node --test tests/test_client.cjs   # 12 agent-side tests
```

Output of the last run: [logs/test-output.txt](logs/test-output.txt).

## LLM logs

Recorded from the real extension in Chromium, driven by a script, with `qwen2.5:3b` in Ollama on Linux (a smaller model than the extension's default, `qwen3:4b`). Each `.md` is the full conversation sent to the model; each `-trace.json` is the tool-call trace.

| Log | Shows |
|---|---|
| [run1](logs/run1-audit-save-dashboard.md) | All three kinds of tool from one prompt |
| [run2](logs/run2-failure-missing-report.md) | Failure: missing report. The model then tries another report and is stopped |
| [run3](logs/run3-read-only-refused.md) | Read-only key refused |
| [run4](logs/run4-delete-needs-approval.md) | Delete waits for Approve |
| [server.log](logs/server.log) | The server's record of every call, role and outcome |

## Other MCP clients

`python -m a11y_server --stdio` serves the same tools to a desktop MCP client, read-only unless `A11Y_ROLE=writer`. Clients that support MCP Apps can render the dashboard inline. To approve a deletion, run the web server alongside; both use the same file.

## Limits

- The audit reads the HTML the server sends. It does not run JavaScript or check colour contrast, and it says so when a page looks script-built. A score of 100 does not prove a page is accessible.
- Small local models word answers poorly at times. The checks above stop wrong actions and false success claims, not awkward sentences.
- Without a model, the built-in planner can only audit, save and show.
- Settings (in `server/.env`): `A11Y_PORT`, `A11Y_USE_PROXY=1` behind a proxy, `A11Y_ALLOW_PRIVATE=127.0.0.1:8765` to audit the local practice page.
