# AccessBridge AI: video script (about 6–7 minutes)

Presenter: Aarthi Swaminathan. Read the **Say** lines in your own words; do the **Do** lines on screen.

## Before you press record (2 minutes)
1. Start Ollama with your extension ID (see README): `$env:OLLAMA_ORIGINS="chrome-extension://YOUR_ID"` then `ollama serve`.
2. `chrome://extensions` -> reload AccessBridge AI (v2.0.0). Pin it.
3. Open https://scholarships.gov.in/ in its own Chrome window. Close other tabs and notifications.
4. Do one practice run so the model is loaded in memory (the first run is slow).
5. Start recording: **Win + Alt + R** (Xbox Game Bar), or Snipping Tool -> Record. Turn the microphone on.

## 1. Introduction (0:00–0:45)
**Do:** show the Chrome window with the scholarship page and the extension icon.
**Say:** "Hello, my name is Aarthi Swaminathan. This is AccessBridge AI, an agentic web accessibility assistant, built as a Chrome extension, and a project I am still building. Many people find websites hard to understand: government and scholarship pages are full of jargon, long forms, deadlines and links that may not be trustworthy. AccessBridge AI helps by reading the page you have open, explaining it in plain language, and checking facts a language model alone would get wrong."

## 2. Why an agent, not just a chatbot (0:45–1:30)
**Do:** open the side panel, go to the **Agent** tab.
**Say:** "A plain LLM cannot see the live page, cannot reliably calculate how many days remain until a deadline, cannot measure reading difficulty, and may invent facts about a website. So I built an agent. A local model, running in Ollama on my own laptop, works in a loop of up to six turns. In every turn it replies with JSON: either a tool call or a final answer. The extension runs the tool, adds the result to the conversation, and calls the model again, so each new query carries the entire history: question, model reply, tool call, tool result, and so on. Nothing leaves my computer."

## 3. The tools (1:30–2:30)
**Do:** scroll the README tools table on screen, or the Agent tab (or show `agent.js` briefly).
**Say:** "The agent has seven custom tools, each with a name, a described argument schema and a helpful error message.
- get_page_text reads the visible page text, with emails and long numbers removed.
- get_form_fields lists the labelled form fields and whether they are required.
- list_links lists links on the page.
- analyse_url checks an address for warning signs such as missing HTTPS or look-alike characters. It never claims a site is safe.
- readability_score calculates a Flesch reading score and grade level.
- find_dates finds dates written on the page.
- days_until calculates the days remaining from today.
If the model sends a wrong argument, such as a badly formatted date, the tool returns a clear error and the model corrects itself. The extension is read-only: it never clicks, types or submits anything."

## 4. Demo 1: safety, reading level, deadlines (2:30–4:00)
**Do:** click **Example 1**, then **Run agent**, approve the permission prompts (website and local Ollama). Let the steps appear; scroll slowly.
**Say:** "Example one asks: does this page's address have warning signs, how hard is the text to read, and are there deadlines, and how many days are left? Watch the reasoning chain. In turn one the model states its thought and calls a tool. Here is the tool call with its arguments, and here is the result. The model then reads the result and decides the next step. [Point at each:] analyse_url, readability_score, find_dates, then days_until, which does the date arithmetic that a model alone could get wrong. Finally the model gives its answer in plain language."
**If a tool error appears:** "This is the error handling working: the tool told the model what was wrong and the model fixed its next call."

## 5. Demo 2: form fields (4:00–4:50)
**Do:** click **Example 2**, **Run agent**.
**Say:** "Example two asks which form fields on the page ask for sensitive information. The agent uses get_form_fields and explains each field. Again, every call and result is visible."

## 6. Demo 3: links (4:50–5:40)
**Do:** click **Example 3**, **Run agent**.
**Say:** "Example three checks where the first five links lead. The agent calls list_links, then analyse_url several times, one per link, and summarises any warning signs."

## 7. Evidence and logs (5:40–6:10)
**Do:** click **Download conversation log (.md)**, open the file briefly. Then open the **Agent trace** tab.
**Say:** "I can download the complete conversation as a markdown log: the system instructions with the tool schemas, each model reply, each tool call and result. The Agent trace tab shows timing and status for every call and can be exported as JSON. These logs are in my GitHub repository."

## 8. Other features and closing (6:10–6:45)
**Do:** switch to the **Explanations** tab, click **Explain this page** (optional, 15 seconds), show the risk badge and the Display tools.
**Say:** "Besides the agent, the extension can highlight difficult terms in English or Hindi, show a risk badge, read explanations aloud, simplify the page, and change page size or contrast for easier reading. Everything runs locally, only on pages I allow, and it never submits forms. This is AccessBridge AI by Aarthi Swaminathan. Thank you for watching."

## After recording
- Stop recording (Win + Alt + R). The video is saved in **Videos > Captures**.
- Upload to YouTube (Unlisted is fine), copy the link.
- Add the YouTube link to the GitHub README.

## Fix-it notes
- Model answers with bad JSON or ignores the tools: try a different local model in the Agent tab (for example qwen3.5:4b).
- "Could not reach Ollama": restart it with the OLLAMA_ORIGINS command.
- Keep each demo to one question; cut dead waiting time when you edit (Clipchamp is on this laptop).
