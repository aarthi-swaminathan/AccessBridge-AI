import './worker_scan.js';
const BASE = 'http://127.0.0.1:8765';
chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});

chrome.runtime.onMessage.addListener((m, sender, reply) => {
  if (m.type === 'scan') { scan(m.tabId).then(page => reply({ ok: true, page }), e => reply({ ok: false, error: e.message })); return true; }
  if (m.type === 'monitor') {
    (async () => {
      await chrome.storage.local.set({ monitor: m.enabled ? { tabId: m.tabId, thread: m.thread, token: m.token, origin: m.origin, model: m.model } : null });
      if (m.enabled) await chrome.alarms.create('watch', { periodInMinutes: 15 }); else await chrome.alarms.clear('watch');
      reply({ ok: true });
    })().catch(e => reply({ ok: false, error: e.message }));
    return true;
  }
});

async function scan(tabId) {
  const tab = await chrome.tabs.get(tabId);
  if (!/^https?:\/\//.test(tab.url || '')) throw Error('Open an HTTP or HTTPS webpage first.');
  const [res] = await chrome.scripting.executeScript({ target: { tabId }, func: globalThis.accessBridgeScan });
  if (!res?.result) throw Error('The page could not be scanned.');
  return res.result;
}

async function waitForRun(runId, token) {
  for (let i = 0; i < 200; i++) {
    const r = await fetch(`${BASE}/runs/${runId}`, { headers: { 'X-AccessBridge-Token': token } }).then(x => x.json());
    if (!['queued', 'running'].includes(r.status)) return r;
    await new Promise(ok => setTimeout(ok, 3000));
  }
  return null;
}

// Scheduled accessibility recheck: new run in the same thread; the agent can call compare_audits.
chrome.alarms.onAlarm.addListener(async a => {
  if (a.name !== 'watch') return;
  const { monitor: m } = await chrome.storage.local.get('monitor');
  if (!m) return;
  try {
    const page = await scan(m.tabId);
    if (page.origin !== m.origin) throw Error('the page moved to a different site');
    const res = await fetch(`${BASE}/runs`, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-AccessBridge-Token': m.token },
      body: JSON.stringify({ mode: 'audit', thread_id: m.thread, model: m.model, monitor: true, page, question: 'Scheduled recheck: compare current accessibility issues with the previous audit and report changes.' }) });
    if (!res.ok) throw Error('backend rejected the recheck (' + res.status + ')');
    const { run_id } = await res.json();
    await chrome.storage.local.set({ monitorStatus: 'Last recheck ' + new Date().toLocaleString() });
    const run = await waitForRun(run_id, m.token);
    const cmp = run?.events.find(e => e.kind === 'tool_result' && e.data.tool === 'compare_audits')?.data.result;
    if (cmp && cmp.changed) {
      chrome.notifications.create('ab-' + run_id, { type: 'basic', iconUrl: 'icon128.png', title: 'AccessBridge: accessibility changed',
        message: `${cmp.previous_issue_count} → ${cmp.current_issue_count} issues on ${m.origin}. Open the side panel for details.` });
    }
  } catch (e) {
    await chrome.alarms.clear('watch');
    await chrome.storage.local.set({ monitor: null, monitorStatus: 'Monitoring stopped: ' + e.message });
  }
});
