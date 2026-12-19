"""Automated end-to-end test of the REAL Chrome extension with a LIVE local model.

What it does:
  1. Starts the FastAPI backend on 127.0.0.1:8765 with an isolated SQLite store.
  2. Launches Playwright Chromium with the unpacked extension loaded (branded Chrome 137+ ignores --load-extension).
  3. Opens the fictional demo form, opens the extension side panel page, connects with the local token.
  4. Run 1 (Audit), Run 2 (follow-up in the same thread on the fixed form: change monitoring),
     Run 3 (New conversation, Assist mode). Checks thread/run IDs, the trace and the final answers.
  5. Opens the web dashboard, saves screenshots to docs/screenshots and Markdown/JSON logs to docs/logs/e2e.

Usage:  python tests/e2e/run_extension_e2e.py [--model qwen2.5:1.5b] [--headed]
Requires: Ollama running with the model pulled, `pip install playwright` and `python -m playwright install chromium`.
"""
import argparse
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

# Playwright browsers live in a normal user folder (%LOCALAPPDATA% may be virtualized for packaged apps, which breaks Chromium).
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(Path.home() / '.accessbridge' / 'ms-playwright'))

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[2]
EXT = ROOT / 'extension'
SHOTS = ROOT / 'docs' / 'screenshots'
LOGS = ROOT / 'docs' / 'logs' / 'e2e'
VIDEO = ROOT / 'docs' / 'video'
PORT = int(os.environ.get('ACCESSBRIDGE_E2E_PORT', '8876'))  # own port, so a running backend on 8765 is untouched
BASE = f'http://127.0.0.1:{PORT}'
RUN_TIMEOUT_MS = 12 * 60 * 1000


def log(msg):
    print(f'[e2e {time.strftime("%H:%M:%S")}] {msg}', flush=True)


def wait_backend(proc):
    for _ in range(60):
        if proc.poll() is not None:
            raise SystemExit(f'Backend exited early; is port {PORT} already in use?')
        try:
            urllib.request.urlopen(BASE + '/ping', timeout=1)
            return
        except Exception:
            time.sleep(0.5)
    raise SystemExit('Backend did not start.')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', default=os.environ.get('ACCESSBRIDGE_MODEL', 'qwen2.5:1.5b'))
    ap.add_argument('--headed', action='store_true')
    a = ap.parse_args()
    SHOTS.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    data_dir = Path(tempfile.mkdtemp(prefix='accessbridge-e2e-'))
    env = dict(os.environ, ACCESSBRIDGE_DB=str(data_dir / 'runs.sqlite3'), ACCESSBRIDGE_MODEL=a.model, ACCESSBRIDGE_PRINT_TOKEN='0')
    # Backend output goes to a file: an unread pipe fills up and freezes the server.
    backend_log = open(data_dir / 'backend.log', 'w', encoding='utf-8')
    backend = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', str(PORT), '--log-level', 'warning'],
                               cwd=ROOT, env=env, stdout=backend_log, stderr=subprocess.STDOUT, text=True)
    failures, results = [], {}
    try:
        wait_backend(backend)
        token = (data_dir / 'token').read_text().strip()
        log(f'backend up, isolated store {data_dir}')
        # Copy the extension to a short path: Chromium fails to spawn when argument paths are very long on Windows.
        ext = data_dir / 'ext'
        shutil.copytree(EXT, ext)
        for f in ext.iterdir():  # point the copied extension at the test port
            if f.suffix in ('.js', '.json', '.html'):
                f.write_text(f.read_text(encoding='utf-8').replace('127.0.0.1:8765', f'127.0.0.1:{PORT}'), encoding='utf-8')
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                str(data_dir / 'profile'), headless=not a.headed, channel='chromium', viewport={'width': 460, 'height': 1000},
                # Record every page: the side-panel video is the working demo for the submission.
                record_video_dir=str(data_dir / 'video'), record_video_size={'width': 460, 'height': 1000},
                args=[f'--disable-extensions-except={ext}', f'--load-extension={ext}'])
            sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker', timeout=15000)
            ext_id = sw.url.split('/')[2]
            log(f'extension loaded: {ext_id}')

            site = ctx.pages[0] if ctx.pages else ctx.new_page()
            site.goto(BASE + '/demo')
            panel = ctx.new_page()
            panel.goto(f'chrome-extension://{ext_id}/panel.html')
            panel.fill('#token', token)
            panel.click('#connect')
            expect(panel.locator('#backendPill')).to_have_text('Connected', timeout=20000)
            panel.eval_on_selector('#settings', 'd => d.open = true')
            panel.select_option('#model', a.model)
            panel.eval_on_selector('#settings', 'd => d.open = false')
            log('panel connected')

            def run(mode, question, label, language='English'):
                panel.check(f'input[name=mode][value={mode}]')
                panel.fill('#question', question)
                panel.select_option('#language', language)
                t0 = time.time()
                panel.click('#run')
                expect(panel.locator('#runState')).to_have_text('running', timeout=30000)
                # Extension pages forbid eval (CSP), so poll from Python instead of wait_for_function.
                deadline = time.time() + RUN_TIMEOUT_MS / 1000
                while panel.locator('#runState').inner_text() in ('queued', 'running'):
                    if time.time() > deadline:
                        raise TimeoutError(f'{label} did not finish')
                    panel.wait_for_timeout(1000)
                ids = panel.locator('#ids').inner_text()
                thread, run_id = re.search(r'TH-[0-9a-f]+', ids).group(), re.search(r'RUN-[0-9a-f]+', ids).group()
                state = panel.locator('#runState').inner_text()
                kinds = [panel.locator('#events li').nth(i).get_attribute('class') for i in range(panel.locator('#events li').count())]
                panel.screenshot(path=str(SHOTS / f'{label}.png'), full_page=True)
                r = json.loads(urllib.request.urlopen(urllib.request.Request(f'{BASE}/runs/{run_id}', headers={'X-AccessBridge-Token': token})).read())
                log(f'{label}: {state} in {time.time() - t0:.0f}s · {r["llm_calls"]} LLM calls · {r["tool_calls"]} tool results · thread {thread[:11]} run {run_id[:12]}')
                results[label] = {'thread': thread, 'run': run_id, 'status': state, 'llm_calls': r['llm_calls'], 'tool_calls': r['tool_calls'],
                                  'tools': [e['data']['tool'] for e in r['events'] if e['kind'] == 'tool_result'], 'answer': r['answer'][:400],
                                  'trace_events': len(kinds), 'seconds': round(time.time() - t0)}
                for f, kind in (('md', 'md'), ('json', 'json')):
                    url = f'{BASE}/runs/{run_id}' + (f'/report?format=md' if kind == 'md' else '')
                    body = urllib.request.urlopen(urllib.request.Request(url, headers={'X-AccessBridge-Token': token})).read().decode()
                    (LOGS / f'{label}.{f}').write_text(body if kind == 'md' else json.dumps(json.loads(body), indent=2, ensure_ascii=False), encoding='utf-8')
                check = lambda ok, msg: ok or failures.append(f'{label}: {msg}')
                check(state == 'completed', f'status {state}: {r["answer"][:200]}')
                check(r['llm_calls'] >= 2, 'expected multiple LLM calls')
                check(r['tool_calls'] >= 1, 'expected at least one tool result')
                check('llm_call' in kinds and 'tool_result' in kinds, 'trace must show LLM and tool steps')
                check(len(panel.locator('#report').inner_text().strip()) > 20, 'final answer visible')
                return thread, run_id

            t1, r1 = run('audit', 'Audit this page for accessibility barriers.', '01_audit_demo_form')
            site.goto(BASE + '/demo/fixed')
            site.bring_to_front(); panel.bring_to_front()
            t2, r2 = run('audit', 'I fixed the form. Compare with my previous audit and tell me what changed.', '02_followup_compare_fixed_form')
            if t2 != t1 or r2 == r1:
                failures.append('follow-up must keep the thread ID and get a new run ID')
            if 'compare_audits' not in results['02_followup_compare_fixed_form']['tools']:
                log('note: model did not choose compare_audits in the follow-up (tool choice is dynamic)')
            panel.click('#new')
            expect(panel.locator('#ids')).to_have_text('No conversation yet')
            site.goto(BASE + '/demo')
            t3, r3 = run('assist', 'What do I need to fill in on this form? Explain simply.', '03_new_conversation_assist')
            if t3 == t1:
                failures.append('new conversation must get a new thread ID')

            # history + insights tabs
            panel.click('#tab-history'); panel.wait_for_selector('#threads li button')
            panel.screenshot(path=str(SHOTS / '04_history_tab.png'), full_page=True)
            panel.click('#tab-insights'); panel.wait_for_selector('#stats .stat')
            panel.screenshot(path=str(SHOTS / '05_insights_tab.png'), full_page=True)
            # web dashboard
            dash = ctx.new_page(); dash.set_viewport_size({'width': 1400, 'height': 1000})
            dash.goto(BASE + '/'); dash.fill('#token', token); dash.click('#load')
            dash.wait_for_selector('#threads li button'); dash.click('#threads li button')
            dash.wait_for_selector('#events tr')
            dash.screenshot(path=str(SHOTS / '06_dashboard.png'), full_page=True)
            dash.wait_for_timeout(1500)
            videos = {'side_panel': panel.video, 'demo_page': site.video, 'dashboard': dash.video}
            ctx.close()  # videos are finalized on close
            VIDEO.mkdir(parents=True, exist_ok=True)
            for name, v in videos.items():
                if v:
                    target = VIDEO / f'accessbridge_e2e_{name}.webm'
                    shutil.copyfile(v.path(), target)
                    log(f'video saved: {target.relative_to(ROOT)} ({target.stat().st_size // 1024} KB)')
        cli = subprocess.run([sys.executable, '-m', 'backend.cli', 'threads', 'list'], cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8')
        (LOGS / 'cli_threads_list.txt').write_text(cli.stdout, encoding='utf-8')
        if cli.returncode != 0 or 'TH-' not in cli.stdout:
            failures.append('CLI could not read the store')
    finally:
        backend.terminate()
        try:
            backend.wait(10)
        except subprocess.TimeoutExpired:
            backend.kill()
    (LOGS / 'summary.json').write_text(json.dumps({'model': a.model, 'results': results, 'failures': failures}, indent=2, ensure_ascii=False), encoding='utf-8')
    log('RESULT: ' + ('PASS' if not failures else 'FAIL\n  ' + '\n  '.join(failures)))
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
