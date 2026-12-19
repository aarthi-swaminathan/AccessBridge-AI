// AccessBridge side panel. All rendering uses textContent (never innerHTML) because results contain webpage text.
const $ = id => document.getElementById(id);
const BASE = 'http://127.0.0.1:8765';
const S = { token: '', thread: null, run: null, latest: null, timer: null, busy: false, tabId: null, origin: null, events: [] };
const SUGGEST = {
  assist: ['What do I need to fill in?', 'Explain this page in simple words', 'Which fields are missing or invalid?'],
  audit: ['Audit this page for accessibility', 'Check colour contrast and labels', 'Compare with my previous audit']
};
const VOICES = { English: 'en-IN', Hindi: 'hi-IN', Tamil: 'ta-IN', Telugu: 'te-IN', Kannada: 'kn-IN', Bengali: 'bn-IN', Marathi: 'mr-IN', French: 'fr-FR', Spanish: 'es-ES' };

async function api(path, body) {
  const r = await fetch(BASE + path, { method: body ? 'POST' : 'GET', headers: { 'Content-Type': 'application/json', 'X-AccessBridge-Token': S.token }, ...(body ? { body: JSON.stringify(body) } : {}) });
  if (!r.ok) { let m = await r.text(); try { m = JSON.parse(m).detail || m; } catch { } throw Error(String(m).slice(0, 300)); }
  return (r.headers.get('content-type') || '').includes('json') ? r.json() : r.text();
}
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const mode = () => document.querySelector('input[name=mode]:checked').value;
function pill(node, text, cls) { node.textContent = text; node.className = 'pill ' + (cls || ''); }

// ---------- tabs (keyboard accessible) ----------
const tabs = [...document.querySelectorAll('[role=tab]')];
function selectTab(t) {
  tabs.forEach(x => { const on = x === t; x.setAttribute('aria-selected', on); x.tabIndex = on ? 0 : -1; $(x.getAttribute('aria-controls')).hidden = !on; });
  t.focus();
  if (t.id === 'tab-history') loadThreads();
  if (t.id === 'tab-insights') loadStats();
}
tabs.forEach((t, i) => { t.onclick = () => selectTab(t); t.onkeydown = e => { if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { selectTab(tabs[(i + (e.key === 'ArrowRight' ? 1 : tabs.length - 1)) % tabs.length]); } }; });

// ---------- connection ----------
async function ping() {
  try { await fetch(BASE + '/ping'); if (!S.token) pill($('backendPill'), 'Backend up · no token', 'running'); return true; }
  catch { pill($('backendPill'), 'Backend offline', 'off'); return false; }
}
async function connect() {
  S.token = $('token').value.trim();
  if (!(await ping())) { $('connection').textContent = 'Backend is not running. Start it with start.ps1 or uvicorn.'; return false; }
  try {
    const h = await api('/health');
    await chrome.storage.local.set({ token: S.token });
    const sel = $('model'), saved = (await chrome.storage.local.get('model')).model;
    sel.replaceChildren(...h.models.map(m => { const o = el('option', null, `${m.name} (${m.parameters || m.size_gb + ' GB'})`); o.value = m.name; return o; }));
    if (!h.models.length) sel.append(Object.assign(el('option', null, h.default_model), { value: h.default_model }));
    sel.value = saved && h.models.some(m => m.name === saved) ? saved : h.default_model;
    $('connection').textContent = `Connected · Ollama ${h.ollama} · default ${h.default_model}`;
    pill($('backendPill'), 'Connected', 'on');
    $('settings').open = false;
    return true;
  } catch (e) {
    $('connection').textContent = 'Connection failed: ' + e.message; pill($('backendPill'), 'Token needed', 'off'); $('settings').open = true; return false;
  }
}
$('connect').onclick = connect;
$('model').onchange = () => chrome.storage.local.set({ model: $('model').value });

function renderChips() {
  const box = document.querySelector('.chips');
  box.replaceChildren(...SUGGEST[mode()].map(s => { const b = el('button', null, s); b.type = 'button'; b.onclick = () => { $('question').value = s; $('question').focus(); }; return b; }));
}
document.querySelectorAll('input[name=mode]').forEach(r => r.onchange = renderChips);

// ---------- run ----------
async function pickTab() {
  // The active tab, or (when the panel itself is focused as a tab, e.g. in automated tests) the most recent web tab.
  const [active] = await chrome.tabs.query({ active: true, currentWindow: true });
  if (active && /^https?:/.test(active.url || '')) return active;
  const tabs = (await chrome.tabs.query({ currentWindow: true })).filter(t => /^https?:/.test(t.url || ''));
  tabs.sort((a, b) => (b.lastAccessed || 0) - (a.lastAccessed || 0));
  if (!tabs[0]) throw Error('Open the webpage you want to check, then click the AccessBridge icon on it.');
  return tabs[0];
}
function setBusy(b) { S.busy = b; $('run').disabled = $('new').disabled = b; $('run').textContent = b ? 'Agent working…' : 'Scan page & run agent'; }
function showIds() { $('ids').textContent = S.thread ? `Thread ${S.thread}\nRun ${S.run || '—'}` : 'No conversation yet'; }

$('run').onclick = async () => {
  if (S.busy) return;
  setBusy(true);
  try {
    if (!S.token && !(await connect())) throw Error('Connect to the backend first (token in the terminal).');
    const tab = await pickTab(); S.tabId = tab.id;
    showResult('queued', 'Reading the authorized page…');
    const scan = await chrome.runtime.sendMessage({ type: 'scan', tabId: tab.id });
    if (!scan?.ok) throw Error(scan?.error || 'Could not read this page. Click the AccessBridge icon on the page to authorize it.');
    S.origin = scan.page.origin;
    const q = $('question').value.trim() || (mode() === 'audit' ? 'Audit this page for accessibility barriers.' : 'What do I need to fill in on this page?');
    const res = await api('/runs', { mode: mode(), thread_id: S.thread, question: q, language: $('language').value, model: $('model').value || null, page: scan.page });
    S.thread = res.thread_id; S.run = res.run_id; S.events = [];
    await chrome.storage.local.set({ thread: S.thread, lastRun: S.run });
    showIds(); $('monitor').disabled = false; $('events').replaceChildren();
    poll();
  } catch (e) { showResult('failed', 'Unable to start: ' + e.message); setBusy(false); }
};

$('new').onclick = async () => {
  if (S.busy) return;
  clearTimeout(S.timer); Object.assign(S, { thread: null, run: null, latest: null, events: [] });
  showIds(); $('events').replaceChildren(); $('resultSection').hidden = true; speechSynthesis.cancel();
  await chrome.storage.local.remove(['thread', 'lastRun']);
  if ($('monitor').checked) { await chrome.runtime.sendMessage({ type: 'monitor', enabled: false }); $('monitor').checked = false; }
  $('monitor').disabled = true; $('question').focus();
};

function showResult(state, text) {
  $('resultSection').hidden = false; pill($('runState'), state, state);
  if (text != null) $('report').textContent = text;
}

async function poll() {
  clearTimeout(S.timer);
  if (!S.run) return;
  try {
    const after = S.events.length ? S.events[S.events.length - 1].step : 0;
    const r = await api(`/runs/${S.run}?after=${after}`);
    S.events.push(...r.events); r.events = S.events; S.latest = r;
    renderEvents(r.events);
    renderProgress(r);
    const active = ['queued', 'running'].includes(r.status);
    showResult(r.status, active ? 'The agent is working. Watch each step in the trace below.' : (r.answer || '(no answer)'));
    if (active) { setBusy(true); S.timer = setTimeout(poll, 900); }
    else { setBusy(false); $('report').focus(); }
  } catch (e) { showResult('failed', 'Connection interrupted: ' + e.message + ' — the run may still be active.'); setBusy(false); }
}

function summarize(e) {
  const d = e.data;
  switch (e.kind) {
    case 'run_started': return `${d.mode} mode · ${d.model} · tools: ${d.available_tools.join(', ')}`;
    case 'context_loaded': return `Carried ${d.previous_messages} earlier messages from this conversation`;
    case 'llm_call': return `LLM call #${d.llm_call} (${d.phase.replace('_', ' ')}) with ${d.message_count} messages`;
    case 'llm_response': return d.tool_calls.length ? 'Chose: ' + d.tool_calls.map(c => `${c.name}(${JSON.stringify(c.arguments ?? {})})`).join(', ') : 'Text: ' + (d.content || '(empty)').slice(0, 140);
    case 'tool_call': return `${d.tool} ${JSON.stringify(d.normalized_arguments ?? d.original_arguments ?? {})}` + (d.normalization_warnings?.length ? ' · normalized: ' + JSON.stringify(d.original_arguments) + ' → ' + JSON.stringify(d.normalized_arguments) : '') + (d.rejected ? ' · rejected' : '');
    case 'tool_result': { const r = d.result; return `${d.tool} → ${r.status}` + (r.issue_count != null ? ` · ${r.issue_count} issues` : '') + (r.message ? ' · ' + r.message : ''); }
    case 'recovery': return 'Recovery: ' + d.type.replaceAll('_', ' ');
    case 'error': return `${d.type}: ${d.message}`;
    case 'final_answer': return 'Final answer grounded in: ' + (d.grounding?.tools_with_results || []).join(', ');
    case 'run_failed': return d.message;
    default: return JSON.stringify(d).slice(0, 140);
  }
}
function eventNode(e) {
  const li = el('li', e.kind);
  const head = el('div', 'head');
  head.append(el('span', 'kind', `${e.step}. ${e.kind.replace('_', ' ')}`), el('span', 'meta', `${e.step_id}${e.duration_ms ? ' · ' + (e.duration_ms / 1000).toFixed(1) + 's' : ''}`));
  const det = el('details'); det.append(el('summary', null, 'Details'), el('pre', null, JSON.stringify(e.data, null, 2)));
  li.append(head, el('div', 'sum', summarize(e)), det);
  return li;
}
function renderEvents(all) {
  const list = $('events');
  for (let i = list.children.length; i < all.length; i++) list.append(eventNode(all[i]));
}
function renderProgress(r) {
  const steps = r.events.filter(e => ['llm_response', 'tool_result', 'recovery', 'error', 'final_answer', 'run_failed'].includes(e.kind)).map(e => {
    const d = e.data;
    const label = e.kind === 'llm_response' ? (d.tool_calls.length ? 'LLM → ' + d.tool_calls.map(c => c.name).join('+') : 'LLM → text') :
      e.kind === 'tool_result' ? '⚙ ' + d.tool : e.kind === 'final_answer' ? '✓ answer' : e.kind === 'run_failed' ? '✕ stopped' : '↻ ' + (d.type || e.kind);
    const li = el('li', ['error', 'run_failed'].includes(e.kind) || d.result?.status === 'error' ? 'err' : 'done', label);
    return li;
  });
  $('progress').replaceChildren(...steps);
}
$('expandAll').onclick = () => { const ds = [...document.querySelectorAll('#events details')]; const open = !ds.every(d => d.open); ds.forEach(d => d.open = open); $('expandAll').textContent = open ? 'Collapse all' : 'Expand all'; };

// ---------- read aloud ----------
$('speak').onclick = () => {
  if (speechSynthesis.speaking) { speechSynthesis.cancel(); $('speak').setAttribute('aria-pressed', 'false'); return; }
  const u = new SpeechSynthesisUtterance($('report').textContent);
  u.lang = VOICES[$('language').value] || 'en-IN';
  const v = speechSynthesis.getVoices().find(v => v.lang === u.lang) || speechSynthesis.getVoices().find(v => v.lang.startsWith(u.lang.slice(0, 2)));
  if (v) u.voice = v;
  u.onend = () => $('speak').setAttribute('aria-pressed', 'false');
  $('speak').setAttribute('aria-pressed', 'true'); speechSynthesis.speak(u);
};

// ---------- exports ----------
function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = Object.assign(document.createElement('a'), { href: url, download: name }); a.click(); setTimeout(() => URL.revokeObjectURL(url), 1500);
}
$('exportJson').onclick = async () => S.run && download(S.run + '.json', JSON.stringify(await api(`/runs/${S.run}`), null, 2), 'application/json');
$('exportCsv').onclick = async () => S.run && download(S.run + '-findings.csv', await api(`/runs/${S.run}/report?format=csv`), 'text/csv');
$('exportMd').onclick = async () => S.run && download(S.run + '.md', await api(`/runs/${S.run}/report?format=md`), 'text/markdown');
$('openReport').onclick = async () => { if (!S.run) return; const html = await api(`/runs/${S.run}/report?format=html`); const url = URL.createObjectURL(new Blob([html], { type: 'text/html' })); chrome.tabs.create({ url }); };

// ---------- monitoring ----------
$('monitor').onchange = async () => {
  const enabled = $('monitor').checked;
  if (enabled && (!S.tabId || !S.thread)) { $('monitor').checked = false; return; }
  const r = await chrome.runtime.sendMessage({ type: 'monitor', enabled, tabId: S.tabId, thread: S.thread, origin: S.origin, token: S.token, model: $('model').value || null });
  $('monitorStatus').textContent = r?.ok ? (enabled ? 'Monitoring on: rechecks every 15 minutes while this tab stays open.' : 'Monitoring off.') : 'Unable to change monitoring: ' + (r?.error || '');
};

// ---------- history ----------
async function loadThreads() {
  const box = $('threads');
  try {
    const q = $('search').value.trim();
    const ts = await api('/threads' + (q ? '?q=' + encodeURIComponent(q) : ''));
    box.replaceChildren(...(ts.length ? ts.map(t => {
      const li = el('li'); const b = el('button', null, t.first_question || '(no question)'); b.onclick = () => openThread(t.thread_id, li);
      li.append(b, el('div', 'small muted mono', `${t.thread_id} · ${t.runs} run(s) · ${t.last_status || ''} · ${(t.last_activity || t.created || '').slice(0, 16).replace('T', ' ')}`));
      return li;
    }) : [el('li', 'muted', 'No conversations found.')]));
  } catch (e) { box.replaceChildren(el('li', 'muted', 'Connect first: ' + e.message)); }
}
async function openThread(id, li) {
  const runs = await api('/threads/' + id);
  const ul = el('ul', 'list');
  runs.forEach(r => { const x = el('li'); const b = el('button', null, `${r.status} · ${r.mode} · ${r.question}`); b.onclick = () => loadRun(r); x.append(b, el('div', 'small mono muted', r.run_id)); ul.append(x); });
  li.querySelector('ul')?.remove(); li.append(ul);
}
function loadRun(r) {
  Object.assign(S, { thread: r.thread_id, run: r.run_id, events: [] });
  chrome.storage.local.set({ thread: S.thread, lastRun: S.run });
  showIds(); $('events').replaceChildren(); selectTab($('tab-run')); poll();
}
$('searchBtn').onclick = loadThreads;
$('search').onkeydown = e => { if (e.key === 'Enter') loadThreads(); };

// ---------- insights ----------
async function loadStats() {
  try {
    const s = await api('/stats');
    const stat = (label, v) => { const d = el('div', 'stat'); d.append(el('b', null, v ?? '—'), el('span', 'small muted', label)); return d; };
    $('stats').replaceChildren(stat('conversations', s.threads), stat('runs', s.runs), stat('completion rate', s.completion_rate != null ? Math.round(s.completion_rate * 100) + '%' : null),
      stat('avg. duration (s)', s.avg_completed_duration_s), stat('avg. LLM calls / run', s.avg_llm_calls), stat('avg. tool calls / run', s.avg_tool_calls));
    const max = Math.max(1, ...Object.values(s.tool_usage).map(t => t.calls));
    $('toolBars').replaceChildren(...Object.entries(s.tool_usage).sort((a, b) => b[1].calls - a[1].calls).map(([n, t]) => {
      const row = el('div', 'bar'); const track = el('span'); const fill = el('span', 'fill'); fill.style.width = (100 * t.calls / max) + '%'; track.append(fill);
      row.append(el('span', null, n), track, el('span', null, String(t.calls))); row.setAttribute('aria-label', `${n}: ${t.calls} calls, ${t.errors} errors`); return row;
    }));
    $('errorList').replaceChildren(...(Object.keys(s.errors_and_recoveries).length ? Object.entries(s.errors_and_recoveries).map(([k, v]) => el('li', null, `${k.replaceAll('_', ' ')}: ${v}`)) : [el('li', 'muted', 'None recorded')]));
  } catch (e) { $('stats').replaceChildren(el('p', 'muted', 'Connect first: ' + e.message)); }
}
$('refreshStats').onclick = loadStats;

// ---------- startup ----------
(async () => {
  renderChips();
  const s = await chrome.storage.local.get(['token', 'thread', 'lastRun', 'monitor', 'monitorStatus']);
  S.token = s.token || ''; $('token').value = S.token; S.thread = s.thread || null;
  $('monitorStatus').textContent = s.monitorStatus || ''; $('monitor').checked = !!s.monitor; $('monitor').disabled = !s.monitor;
  showIds();
  if (S.token) { if (await connect() && s.lastRun) { S.run = s.lastRun; poll(); } }
  else { $('settings').open = true; await ping(); }
  setInterval(ping, 15000);
})();
