"""Capture a page snapshot with the SAME scanner the extension injects (extension/worker_scan.js).

Usage:
  python scripts/capture_snapshot.py <url-or-demo-file> <out.json>
Local demo files are served as http://127.0.0.1:8765/demo... through a Playwright route, so no backend is needed.
"""
import os
import json
import sys
from pathlib import Path

# Playwright browsers live in a normal user folder (%LOCALAPPDATA% may be virtualized for packaged apps, which breaks Chromium).
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(Path.home() / '.accessbridge' / 'ms-playwright'))

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SCANNER = (ROOT / 'extension' / 'worker_scan.js').read_text(encoding='utf-8')
DEMOS = {'demo/sample.html': 'http://127.0.0.1:8765/demo', 'demo/sample_fixed.html': 'http://127.0.0.1:8765/demo/fixed'}


def capture(target, page_obj=None):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        if target in DEMOS:
            url = DEMOS[target]
            html = (ROOT / target).read_text(encoding='utf-8')
            page.route(url, lambda route: route.fulfill(body=html, content_type='text/html'))
        else:
            url = target
        page.goto(url, wait_until='domcontentloaded', timeout=45000)
        page.wait_for_timeout(800)
        page.add_script_tag(content=SCANNER)
        snap = page.evaluate('accessBridgeScan()')
        browser.close()
        return snap


if __name__ == '__main__':
    snap = capture(sys.argv[1])
    Path(sys.argv[2]).write_text(json.dumps(snap, indent=1, ensure_ascii=False), encoding='utf-8')
    print(f"{sys.argv[2]}: {len(snap['controls'])} controls, {len(snap['texts'])} texts, {len(snap['images'])} images")
