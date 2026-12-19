"""Open Chromium with the AccessBridge extension loaded, the demo form, and the side panel pre-connected.

The panel page opens as a tab (Playwright cannot click the toolbar icon); it works exactly like the side
panel and scans the most recently used web tab. The token is read from ~/.accessbridge/token locally.
The browser profile is kept in ~/.accessbridge/browser-profile so settings persist between launches.
"""
import os
import shutil
import sys
from pathlib import Path

# Playwright browsers live in a normal user folder (%LOCALAPPDATA% may be virtualized for packaged apps, which breaks Chromium).
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(Path.home() / '.accessbridge' / 'ms-playwright'))

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
EXT = ROOT / 'extension'
HOME = Path.home() / '.accessbridge'

# Load from a short path (very long Windows paths make Chromium fail to start). Refreshed on every launch.
EXT_COPY = HOME / 'extension'
shutil.rmtree(EXT_COPY, ignore_errors=True)
shutil.copytree(EXT, EXT_COPY)

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(str(HOME / 'browser-profile'), headless=False, channel='chromium', no_viewport=True,
                                               args=[f'--disable-extensions-except={EXT_COPY}', f'--load-extension={EXT_COPY}', '--start-maximized'])
    sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event('serviceworker', timeout=15000)
    ext_id = sw.url.split('/')[2]
    site = ctx.pages[0] if ctx.pages else ctx.new_page()
    site.goto('http://127.0.0.1:8765/demo')
    panel = ctx.new_page()
    panel.goto(f'chrome-extension://{ext_id}/panel.html')
    token = (HOME / 'token').read_text().strip()
    panel.fill('#token', token)
    panel.click('#connect')
    print(f'Chromium is open with AccessBridge ({ext_id}). Close the browser window to finish.', flush=True)
    try:
        while ctx.pages:
            ctx.pages[0].wait_for_timeout(1000)
    except Exception:
        pass
    sys.exit(0)
