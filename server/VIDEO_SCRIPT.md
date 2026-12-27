# Video script (about 3 minutes)

Before recording: start the server and Ollama, open the owner link, delete `server/data/reports.json` for a clean start. Keep `.env` and the server's startup lines (they show the keys) off screen.

1. **Intro (20 s)**: "This is my Session 3 agent, AccessBridge, now connected to my own MCP server with an internet tool, file CRUD and a Prefab UI."
2. **Connect (20 s)**: Agent tab, MCP server box, Test connection. Read out the six tools.
3. **The prompt (60 s)**: run Example 4. Point at each tool call in the panel and at the server terminal logging it.
4. **UI (40 s)**: dashboard tabs: This report, Problems (open a row), What if I fix it? (flip a switch), All reports.
5. **Failure (20 s)**: "Change the status of report R-0042 to fixed." Show `REPORT_NOT_FOUND` and its next step.
6. **Permission (20 s)**: paste the reader key, "Mark report R-0001 as fixed." Show `PERMISSION_DENIED`, then paste the writer key back.
7. **Approval (30 s)**: "Delete report R-0001." Show that nothing is deleted until you press Approve.
8. **Tests (10 s)**: run `python -m pytest`.
