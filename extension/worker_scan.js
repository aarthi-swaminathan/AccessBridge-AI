// Page snapshot. Runs only in a tab the user authorized (action click / activeTab, or the local demo host).
// It never reads field values, password fields, cookies, query strings or hidden inputs.
function accessBridgeScan() {
  const visible = e => !!(e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden');
  const norm = s => String(s || '').replace(/\s+/g, ' ').trim().slice(0, 180);
  const byIds = ids => (ids || '').split(/\s+/).map(id => document.getElementById(id)?.textContent || '').join(' ').trim();
  const label = e => norm(e.getAttribute('aria-label') || byIds(e.getAttribute('aria-labelledby')) ||
    Array.from(e.labels || []).map(l => l.textContent).join(' ') ||
    (e.matches('button,a,[role=button]') ? e.textContent : '') || e.getAttribute('title') ||
    (e.matches('input[type=submit],input[type=button]') ? e.value : '') || (e.matches('a img') ? e.alt : ''));
  const esc = e => e.id ? '#' + CSS.escape(e.id) : e.tagName.toLowerCase() + (e.getAttribute('name') ? '[name="' + norm(e.getAttribute('name')).replace(/["\\]/g, '') + '"]' : '');
  function colors(e) {
    const cs0 = getComputedStyle(e);
    let bg = null;
    for (let p = e; p; p = p.parentElement) {
      const cs = getComputedStyle(p);
      if (cs.backgroundImage !== 'none' || Number(cs.opacity) < 1) return null;   // cannot estimate reliably
      const c = cs.backgroundColor;
      if (c === 'transparent' || /,\s*0\)$/.test(c)) continue;
      if (c.startsWith('rgba(') && !/,\s*1\)$/.test(c)) return null;            // semi-transparent layer
      bg = c; break;
    }
    return { fg: cs0.color, bg: bg || 'rgb(255, 255, 255)', size: parseFloat(cs0.fontSize), weight: parseInt(cs0.fontWeight) || 400 };
  }
  const elements = Array.from(document.querySelectorAll('input:not([type=hidden]):not([type=password]),select,textarea,button,a[href],[role=button],[tabindex]')).filter(visible).slice(0, 120);
  const controls = elements.map((e, i) => ({
    id: 'C' + (i + 1), selector: esc(e), tag: e.tagName.toLowerCase(), type: e.getAttribute('type') || '', label: label(e),
    required: !!e.required, missing: !!e.validity?.valueMissing, invalid: !!(e.validity && !e.validity.valid),
    formatError: !!(e.validity?.typeMismatch || e.validity?.patternMismatch), disabled: !!e.disabled,
    tabIndex: e.tabIndex, role: e.getAttribute('role') || '', autocomplete: e.getAttribute('autocomplete') || '',
    hint: norm(byIds(e.getAttribute('aria-describedby'))), upload: e.type === 'file' ? norm(e.accept) : ''
  }));
  const texts = Array.from(document.querySelectorAll('p,label,h1,h2,h3,h4,h5,h6,button,a,li,span,td,th,dt,dd,figcaption'))
    .filter(e => visible(e) && e.childElementCount === 0 && norm(e.textContent)).slice(0, 100)
    .map((e, i) => ({ id: 'T' + (i + 1), selector: esc(e), text: norm(e.textContent), colors: colors(e) }));
  const headings = Array.from(document.querySelectorAll('h1,h2,h3,h4,h5,h6')).filter(visible).slice(0, 80).map(e => ({ level: Number(e.tagName[1]), text: norm(e.textContent) }));
  const images = Array.from(document.images).filter(visible).slice(0, 80).map((e, i) => ({
    id: 'I' + (i + 1), selector: esc(e), altPresent: e.hasAttribute('alt'),
    decorative: e.getAttribute('role') === 'presentation' || e.getAttribute('aria-hidden') === 'true' || e.getAttribute('alt') === ''
  }));
  return { origin: location.origin, title: norm(document.title), controls, texts, headings, images, lang: document.documentElement.lang || '', sampled: true };
}
globalThis.accessBridgeScan = accessBridgeScan;
