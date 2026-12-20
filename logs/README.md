# Agent logs

Real runs of the agent with the local model qwen3:4b (Ollama) on https://scholarships.gov.in/ (page snapshot taken 2026-12-20).

| File | What it is |
|---|---|
| example1-log.md / example1-trace.json | Example 1: address, reading level, deadlines, days left |
| example2-log.md / example2-trace.json | Example 2: form fields |
| example3-log.md / example3-trace.json | Example 3: where the first 5 links lead |

The `-log.md` files are the full conversation (system instructions with tool schemas, every LLM reply, every tool call and result). The `-trace.json` files list each call with status and timing.

How they were produced: the real panel and agent code were run in a browser test page with a stand-in for the Chrome extension API, so the page text and links came from a saved snapshot of the live page. To make logs from the installed extension, open the Agent tab and click **Download conversation log (.md)** after each run.
