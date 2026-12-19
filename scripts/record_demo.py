"""Record a captioned demo video of the REAL plugin, scene by scene, mapped to the EAG V4 Assignment 3 criteria.

Everything shown is live: real extension code, real backend, real local LLM (Ollama). Nothing is mocked or sped up.
The side panel is docked next to the webpage (an iframe of the extension's own panel.html, exactly like Chrome's
side panel), and caption banners explain which assignment criterion each scene demonstrates.

Usage:  python scripts/record_demo.py [--model qwen2.5:1.5b]
Output: docs/video/accessbridge_assignment_demo.webm (+ scene screenshots in docs/video/frames/)
Uses your normal execution store (~/.accessbridge/runs.sqlite3), so the recorded runs also appear in History/CLI.
"""
import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(Path.home() / '.accessbridge' / 'ms-playwright'))
from playwright.sync_api import sync_playwright  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'docs' / 'video'
FRAMES = OUT / 'frames'
PORT = int(os.environ.get('ACCESSBRIDGE_DEMO_PORT', '8877'))
BASE = f'http://127.0.0.1:{PORT}'
W, H, PANEL_W, CAP_H = 1440, 900, 480, 92
PY = sys.executable


def log(m):
    print(f'[demo {time.strftime("%H:%M:%S")}] {m}', flush=True)


CAPTION_JS = """([tag, title, body]) => {
  let c = document.getElementById('ab-caption');
  if (!c) { c = document.createElement('div'); c.id = 'ab-caption'; document.documentElement.appendChild(c); }
  c.style.cssText = 'position:fixed;left:0;top:0;right:0;height:%dpx;z-index:2147483647;background:#0f3d38;color:#fff;font:15px/1.35 system-ui,Segoe UI,sans-serif;padding:12px 22px;box-shadow:0 2px 10px #0004;display:flex;gap:16px;align-items:center';
  c.innerHTML = '';
  const t = document.createElement('div'); t.textContent = tag; t.style.cssText = 'background:#f2b33d;color:#1d1d1d;font-weight:800;border-radius:8px;padding:6px 10px;white-space:nowrap;font-size:13px';
  const box = document.createElement('div'); const h = document.createElement('div'); h.textContent = title; h.style.cssText = 'font-weight:750;font-size:18px';
  const p = document.createElement('div'); p.textContent = body; p.style.cssText = 'opacity:.92;font-size:14px'; box.append(h, p); c.append(t, box);
}""" % CAP_H

DOCK_JS = """(src) => {
  if (document.getElementById('abpanel')) return;
  const st = document.createElement('style');
  st.textContent = 'html{scroll-padding-top:%dpx} body{margin:%dpx 0 0 48px !important;max-width:760px !important}';
  document.head.appendChild(st);
  const f = document.createElement('iframe'); f.id = 'abpanel'; f.src = src; f.title = 'AccessBridge AI side panel';
  f.style.cssText = 'position:fixed;right:0;top:%dpx;width:%dpx;height:calc(100vh - %dpx);border:0;border-left:3px solid #0f6b60;background:#fff;z-index:2147483646;box-shadow:-4px 0 14px #0002';
  document.documentElement.appendChild(f);
}""" % (CAP_H + 10, CAP_H + 28, CAP_H, PANEL_W, CAP_H)

HIGHLIGHT_JS = "el => { el.scrollIntoView({block: 'center', behavior: 'smooth'}); el.style.outline = '4px solid #f2b33d'; el.style.outlineOffset = '2px'; }"


def card(title, lines, foot=''):
    items = ''.join(f'<li>{html.escape(x)}</li>' for x in lines)
    return f"""<!doctype html><html lang=en><meta charset=utf-8><title>{html.escape(title)}</title>
<body style="margin:0;height:100vh;display:grid;place-items:center;background:linear-gradient(135deg,#0f3d38,#14685f);color:#fff;font:20px/1.5 system-ui,Segoe UI,sans-serif">
<div style="max-width:1050px;padding:40px"><div style="display:flex;gap:16px;align-items:center"><div style="background:#fff;color:#0f6b60;font-weight:900;border-radius:14px;width:64px;height:64px;display:grid;place-items:center;font-size:26px">AB</div>
<h1 style="margin:0;font-size:38px">{html.escape(title)}</h1></div><ul style="margin-top:26px">{items}</ul>
<p style="opacity:.8;font-size:16px;margin-top:22px">{html.escape(foot)}</p></div></body></html>"""


def terminal(title, blocks):
    body = ''.join(f'<div style="color:#8fd9c9;margin-top:14px">PS&gt; {html.escape(cmd)}</div><pre style="margin:4px 0 0;white-space:pre-wrap">{html.escape(out)}</pre>' for cmd, out in blocks)
    return f"""<!doctype html><html lang=en><meta charset=utf-8><title>{html.escape(title)}</title>
<body style="margin:0;padding:{CAP_H + 16}px 28px 28px;background:#0c1716;color:#e8f2ef;font:13px/1.45 Consolas,ui-monospace,monospace">{body}</body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default=os.environ.get('ACCESSBRIDGE_MODEL', 'qwen2.5:1.5b'))
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(FRAMES, ignore_errors=True)
    FRAMES.mkdir(parents=True)
    work = Path(tempfile.mkdtemp(prefix='ab-demo-'))

    # Extension copy: short path, demo port, and panel.html made frame-able on the local demo host only.
    ext = work / 'ext'
    shutil.copytree(ROOT / 'extension', ext)
    for f in ext.iterdir():
        if f.suffix in ('.js', '.json', '.html'):
            f.write_text(f.read_text(encoding='utf-8').replace('127.0.0.1:8765', f'127.0.0.1:{PORT}'), encoding='utf-8')
    man = json.loads((ext / 'manifest.json').read_text(encoding='utf-8'))
    man['web_accessible_resources'] = [{'resources': ['panel.html', 'panel.js', 'style.css'], 'matches': ['http://127.0.0.1/*']}]
    (ext / 'manifest.json').write_text(json.dumps(man), encoding='utf-8')

    env = dict(os.environ, ACCESSBRIDGE_MODEL=a.model, ACCESSBRIDGE_PRINT_TOKEN='0')
    blog = open(work / 'backend.log', 'w', encoding='utf-8')
    backend = subprocess.Popen([PY, '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', str(PORT), '--log-level', 'warning'],
                               cwd=ROOT, env=env, stdout=blog, stderr=subprocess.STDOUT)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(BASE + '/ping', timeout=1)
                break
            except Exception:
                time.sleep(0.5)
        token = (Path.home() / '.accessbridge' / 'token').read_text().strip()
        hdr = {'X-AccessBridge-Token': token}
        get = lambda path: json.loads(urllib.request.urlopen(urllib.request.Request(BASE + path, headers=hdr)).read())

        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                str(work / 'profile'), headless=True, channel='chromium', viewport={'width': W, 'height': H},
                record_video_dir=str(work / 'video'), record_video_size={'width': W, 'height': H},
                args=[f'--disable-extensions-except={ext}', f'--load-extension={ext}'])
            sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker', timeout=15000)
            ext_id = sw.url.split('/')[2]
            panel_src = f'chrome-extension://{ext_id}/panel.html'
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            shot_n = [0]

            def shot(name):
                shot_n[0] += 1
                page.screenshot(path=str(FRAMES / f'{shot_n[0]:02d}_{name}.png'))

            def caption(tag, title, body):
                page.evaluate(CAPTION_JS, [tag, title, body])

            def stage(url):
                page.goto(url)
                page.evaluate(DOCK_JS, panel_src)
                fr = page.frame_locator('#abpanel')
                fr.locator('#run').wait_for()
                return fr

            def highlight(loc):
                loc.evaluate(HIGHLIGHT_JS)

            def run_agent(fr, mode, question, label):
                fr.locator(f'input[name=mode][value={mode}]').check()
                q = fr.locator('#question')
                q.fill('')
                q.type(question, delay=18)
                page.wait_for_timeout(600)
                fr.locator('#run').click()
                t0 = time.time()
                last = 0
                while True:
                    page.wait_for_timeout(1000)
                    state = fr.locator('#runState').inner_text() if fr.locator('#runState').is_visible() else ''
                    n = fr.locator('#events li').count()
                    if n != last and n:
                        fr.locator('#events li').nth(n - 1).scroll_into_view_if_needed()
                        last = n
                    if state and state not in ('queued', 'running'):
                        break
                    if time.time() - t0 > 600:
                        raise TimeoutError(label)
                ids = fr.locator('#ids').inner_text()
                run_id = re.search(r'RUN-[0-9a-f]+', ids).group()
                thread = re.search(r'TH-[0-9a-f]+', ids).group()
                log(f'{label}: {state} in {time.time() - t0:.0f}s ({run_id[:12]})')
                return state, thread, run_id

            # ---- Scene 0: title card -------------------------------------------------------------------
            page.set_content(card('AccessBridge AI: Agentic Chrome Plugin', [
                'EAG V4 Assignment 3: a live recording of the real extension and a real local LLM (Ollama, ' + a.model + ')',
                'Task an LLM cannot do alone: it cannot see your webpage, compute WCAG contrast ratios, read form validity or diff audits',
                '1 · LLM called multiple times in a loop; every query carries all past interaction',
                '2 · Reasoning chain shown: every tool call and tool result, not only the final answer',
                '3 · Six custom tools · 4 · clear names, described schemas, helpful errors · 5 · kept simple',
            ], 'Nothing in this video is mocked, scripted or sped up. Waiting time is real local inference on a CPU-only laptop.'))
            page.wait_for_timeout(7000)
            shot('title')

            # ---- Scene 1: the plugin ---------------------------------------------------------------------
            fr = stage(BASE + '/demo')
            caption('THE PLUGIN', 'AccessBridge side panel next to a fictional registration form',
                    'Manifest V3 extension + local Python backend + Ollama. It scans only the page you ask it to, never typed values or passwords.')
            fr.locator('#settings').evaluate('d => d.open = true')
            fr.locator('#token').fill(token)
            fr.locator('#connect').click()
            fr.locator('#backendPill').filter(has_text='Connected').wait_for(timeout=20000)
            fr.locator('#settings').evaluate('d => d.open = true')
            fr.locator('#model').select_option(a.model)
            highlight(fr.locator('#model'))
            page.wait_for_timeout(3500)
            shot('connected')
            fr.locator('#settings').evaluate('d => d.open = false')
            fr.locator('#new').click()

            # ---- Scene 2: Assist mode, agent loop ---------------------------------------------------------
            caption('CRITERIA 1 + 2', 'Assist mode: the LLM decides which tools to call, in a loop',
                    'Watch the Agent trace fill live: LLM call → tool call → tool result → next LLM call (with everything so far) → final answer.')
            state, thread, run1 = run_agent(fr, 'assist', 'What do I need to fill in on https://example.com/form? Explain simply.', 'assist')
            caption('CRITERION 2', 'Result plus the full reasoning chain, not only the answer',
                    'Progress chips summarise the chain; each trace step expands to the exact data. Thread ID and Run ID identify this request.')
            highlight(fr.locator('#progress'))
            page.wait_for_timeout(3000)
            shot('assist_result')
            highlight(fr.locator('#report'))
            page.wait_for_timeout(4000)
            r1 = get(f'/runs/{run1}')
            norm = [e for e in r1['events'] if e['kind'] == 'tool_call' and e['data'].get('normalization_warnings')]
            calls = fr.locator('#events li.tool_call')
            if calls.count():
                idx = next((i for i, e in enumerate([e for e in r1['events'] if e['kind'] == 'tool_call']) if e['data'].get('normalization_warnings')), 0)
                tc = calls.nth(idx)
                tc.locator('summary').click()
                highlight(tc)
                if norm:
                    caption('CRITERION 4', 'Helpful error handling: a hallucinated argument was repaired, not fatal',
                            f'The model sent {json.dumps(norm[0]["data"]["original_arguments"])[:90]}. The tool registry dropped it (tools never open URLs), logged a warning, and the loop continued.')
                else:
                    caption('CRITERION 4', 'Every tool call is validated against its schema',
                            'Original and normalized arguments are recorded for each call; unknown keys such as a URL are dropped and never fetched.')
                page.wait_for_timeout(6000)
                shot('tool_call_detail')
            llm2 = fr.locator('#events li.llm_call').nth(1)
            if llm2.count():
                llm2.locator('summary').click()
                highlight(llm2)
                caption('CRITERION 1', 'Each LLM query carries ALL past interaction',
                        'This second LLM call was sent the system prompt, the user query, the LLM\'s tool calls and every tool result so far (see "messages").')
                page.wait_for_timeout(7000)
                shot('llm_call_history')

            # ---- Scene 3: Audit mode, deterministic tools ---------------------------------------------------
            caption('TASK AN LLM CANNOT DO ALONE', 'Audit mode: deterministic tools compute the facts, the LLM interprets them',
                    'audit_accessibility computes WCAG contrast ratios, missing labels, keyboard reachability and heading order from the live page.')
            state, _, run2 = run_agent(fr, 'audit', 'Audit this page for accessibility barriers and how to fix them.', 'audit')
            res = fr.locator('#events li.tool_result').last
            res.locator('summary').click()
            highlight(res)
            caption('CRITERION 2', 'Tool result: real numbers from code, e.g. "Contrast 2.32:1 is below 4.5:1"',
                    'The final answer is checked: element IDs it cites must exist in the tool results, otherwise the agent asks the LLM to rewrite.')
            page.wait_for_timeout(6000)
            shot('audit_tool_result')
            highlight(fr.locator('#report'))
            page.wait_for_timeout(4000)
            shot('audit_answer')

            # ---- Scene 4: follow-up in the same conversation ------------------------------------------------
            fr = stage(BASE + '/demo/fixed')
            caption('CRITERION 1', 'Follow-up on the repaired page: same Thread ID, new Run ID',
                    'The developer fixed the form. The earlier queries, tool calls and results are carried into this new run so the agent can compare.')
            fr.locator('#backendPill').filter(has_text='Connected').wait_for(timeout=20000)
            page.wait_for_timeout(2500)
            state, thread2, run3 = run_agent(fr, 'audit', 'I fixed the form. Compare with my previous audit: what changed?', 'follow-up')
            first = fr.locator('#events li').nth(1)
            first.locator('summary').click()
            highlight(first)
            caption('CRITERION 1', f'Context loaded from the conversation (thread {thread2[:14]}…)',
                    'Same thread as before (' + ('verified' if thread2 == thread else 'different!') + '), new run ID. Change Monitor tool: compare_audits diffs previous vs current findings.')
            page.wait_for_timeout(6000)
            shot('followup_context')
            highlight(fr.locator('#report'))
            page.wait_for_timeout(5000)
            shot('followup_answer')

            # ---- Scene 5: the tools -------------------------------------------------------------------------
            tools = get('/tools')
            rows = ''.join(f"<tr><td><b>{html.escape(t['name'])}</b></td><td>{html.escape(t['group'])}</td><td>{html.escape(', '.join(t['modes']))}</td>"
                           f"<td>{html.escape(t['description'])}</td><td><code>{html.escape(json.dumps(t['parameters']['properties']))}</code></td></tr>" for t in tools)
            page.set_content(f"""<!doctype html><html lang=en><meta charset=utf-8><title>Tools</title><body style="margin:0;padding:{CAP_H + 20}px 30px;font:14px/1.45 system-ui;color:#17312f">
<table style="border-collapse:collapse;width:100%"><thead><tr style="background:#e3f1ec"><th style="text-align:left;padding:8px">Tool</th><th style="text-align:left">Group</th><th style="text-align:left">Modes</th><th style="text-align:left">Description given to the LLM</th><th style="text-align:left">Parameter schema</th></tr></thead>
<tbody>{rows}</tbody></table>
<h3 style="margin-top:26px">Structured error returned to the LLM (example)</h3>
<pre style="background:#f1f5f3;padding:12px;border-radius:8px">{{"status": "error", "error_code": "invalid_argument",
 "message": "\\"section\\" must be one of ['all', 'form', 'structure']; got \\"everything\\".",
 "how_to_fix": "Retry inspect_page with a listed value or omit \\"section\\"."}}</pre></body></html>""")
            page.add_style_tag(content='td{border-bottom:1px solid #d6e2de;padding:8px;vertical-align:top} code{font-size:12px;word-break:break-all}')
            caption('CRITERIA 3 + 4', 'Six custom tools in six groups, each with a clear name, described schema and helpful errors',
                    'Only these registered functions are callable by the LLM. Sessions, IDs, logging and storage are kept outside the tool registry.')
            page.wait_for_timeout(9000)
            shot('tools')

            # ---- Scene 6: dashboard ---------------------------------------------------------------------------
            page.goto(BASE + '/')
            page.fill('#token', token)
            page.fill('#q', thread)
            page.click('#load')
            page.wait_for_selector('#threads li button')
            page.click('#threads li button')
            page.wait_for_selector('#events tr')
            page.evaluate('document.body.style.paddingTop = "%dpx"' % CAP_H)
            caption('LOGS', 'Web dashboard: the same persistent execution store',
                    'Every Step ID with timestamp, LLM input/output, tool name, original + normalized arguments, results, durations and token usage.')
            page.wait_for_timeout(3000)
            for d in page.locator('#events tr details').all()[:4]:
                d.locator('summary').click()
            page.wait_for_timeout(5000)
            shot('dashboard')

            # ---- Scene 7: CLI ---------------------------------------------------------------------------------
            cli = lambda *args: subprocess.run([PY, '-m', 'backend.cli', *args], cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8').stdout
            show = cli('run', 'show', run1)
            show = '\n'.join(show.splitlines()[:28])
            page.set_content(terminal('CLI', [
                ('python -m backend.cli thread show ' + thread, cli('thread', 'show', thread)),
                ('python -m backend.cli run show ' + run1, show),
                ('python -m backend.cli run errors ' + run1, cli('run', 'errors', run1)),
            ]))
            caption('LOGS', 'CLI tracker reading the same SQLite store',
                    'List conversations, search by Thread/Run ID, view status and full history, stream live events, inspect tool calls, review errors, export JSON/CSV/Markdown.')
            page.wait_for_timeout(5000)
            page.mouse.wheel(0, 500)
            page.wait_for_timeout(5000)
            shot('cli')

            # ---- Scene 8: closing card ------------------------------------------------------------------------
            r_all = [get(f'/runs/{r}') for r in (run1, run2, run3)]
            summary = [f"{r['mode']} run: {r['status']} · {r['llm_calls']} LLM calls · tools: {', '.join(dict.fromkeys(e['data']['tool'] for e in r['events'] if e['kind'] == 'tool_result'))}" for r in r_all]
            page.set_content(card('What you just saw (live)', summary + [
                'Same thread across the follow-up, new run ID each request, step IDs for every event',
                'Full logs: docs/logs (Markdown + JSON) · dashboard · CLI · side panel exports',
            ], 'Automated checks do not certify WCAG compliance. AccessBridge never fills in or submits forms.'))
            page.wait_for_timeout(8000)
            shot('closing')
            video = page.video
            ctx.close()
            target = OUT / 'accessbridge_assignment_demo.webm'
            shutil.copyfile(video.path(), target)
            log(f'video: {target.relative_to(ROOT)} ({target.stat().st_size // 1024} KB)')
            (OUT / 'assignment_demo_runs.json').write_text(json.dumps({'model': a.model, 'thread_id': thread, 'runs': [
                {'run_id': r['run_id'], 'mode': r['mode'], 'status': r['status'], 'llm_calls': r['llm_calls'], 'tool_calls': r['tool_calls'], 'question': r['question']} for r in r_all]}, indent=2), encoding='utf-8')
    finally:
        backend.terminate()
        try:
            backend.wait(10)
        except subprocess.TimeoutExpired:
            backend.kill()


if __name__ == '__main__':
    main()
