"""Accessibility Auditor: deterministic checks. The LLM interprets results; it never computes them."""
import re
from .registry import register

CHECKS = ['labels', 'contrast', 'keyboard', 'alt_text', 'headings', 'language']


def luminance(rgb):
    """WCAG relative luminance of an opaque CSS rgb()/rgba(...,1) colour, else None."""
    m = re.fullmatch(r'rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*1(?:\.0+)?)?\s*\)', rgb or '')
    if not m:
        return None
    v = [int(x) / 255 for x in m.groups()]
    if max(v) > 1:
        return None
    v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return sum(a * b for a, b in zip(v, [0.2126, 0.7152, 0.0722]))


def contrast(fg, bg):
    """WCAG contrast ratio between two colours, or None when either is unknown."""
    a, b = luminance(fg), luminance(bg)
    if a is None or b is None:
        return None
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def run_audit(page, checks=None):
    """Internal helper shared by the auditor, report generator and change monitor."""
    checks = checks or CHECKS
    issues = []
    nodes, unresolved = 0, 0

    def add(category, element, detail, fix, wcag):
        issues.append({'category': category, 'element': element, 'detail': detail, 'recommendation': fix, 'wcag': wcag})

    controls = [c for c in page.get('controls', []) if not c.get('disabled')]
    if 'labels' in checks:
        for c in controls:
            nodes += 1
            if not c.get('label'):
                kind = c.get('type') or c.get('role') or c.get('tag')
                add('label', c.get('id'), f'{c.get("tag")} ({kind}) has no accessible name.',
                    'Add a <label for>, aria-label or visible text.', '1.3.1 / 4.1.2')
    if 'keyboard' in checks:
        for c in controls:
            if c.get('role') == 'button' and c.get('tag') not in ('button', 'a') and c.get('tabIndex', -1) < 0:
                add('keyboard', c.get('id'), 'Custom role="button" element is not reachable with the Tab key.',
                    'Use a native <button>, or add tabindex="0" and Enter/Space handlers.', '2.1.1')
            if c.get('tabIndex', 0) > 0:
                add('keyboard', c.get('id'), f'Positive tabindex ({c.get("tabIndex")}) overrides the natural focus order.',
                    'Remove positive tabindex values.', '2.4.3')
    if 'alt_text' in checks:
        for i in page.get('images', []):
            nodes += 1
            if not i.get('altPresent') and not i.get('decorative'):
                add('alt_text', i.get('id'), 'Image has no alt attribute.',
                    'Add descriptive alt text, or alt="" if the image is decorative.', '1.1.1')
    if 'contrast' in checks:
        for t in page.get('texts', []):
            nodes += 1
            col = t.get('colors') or {}
            ratio = contrast(col.get('fg'), col.get('bg'))
            if ratio is None:
                unresolved += 1
                continue
            size, weight = col.get('size', 0), col.get('weight', 400)
            large = size >= 24 or (size >= 18.66 and weight >= 700)
            need = 3.0 if large else 4.5
            if ratio < need:
                add('contrast', t.get('id'), f'Contrast {ratio:.2f}:1 is below {need}:1 ("{t.get("text", "")[:50]}").',
                    'Darken the text or lighten the background.', '1.4.3')
    if 'headings' in checks:
        heads = page.get('headings', [])
        if heads and heads[0].get('level') != 1:
            add('heading', 'H' + str(heads[0].get('level')), 'The page does not start with an H1.',
                'Start the main content with one H1.', '1.3.1')
        prev = 0
        for h in heads:
            lvl = h.get('level', 0)
            if prev and lvl > prev + 1:
                add('heading', f'H{lvl}', f'Heading jumps from H{prev} to H{lvl} ("{h.get("text", "")[:40]}").',
                    'Do not skip heading levels.', '1.3.1')
            prev = lvl
    if 'language' in checks:
        if not page.get('lang'):
            add('language', 'html', 'The page does not declare its language (lang attribute).',
                'Add lang="en" (or the correct code) to <html>.', '3.1.1')
        if not page.get('title'):
            add('language', 'title', 'The page has no title.', 'Add a descriptive <title>.', '2.4.2')
    counts = {}
    for i in issues:
        counts[i['category']] = counts.get(i['category'], 0) + 1
    return {'checks_run': checks, 'issue_count': len(issues), 'issues_by_category': counts, 'issues': issues,
            'nodes_checked': nodes, 'contrast_samples_unresolved': unresolved,
            'limitations': 'Automated heuristics on a visible top-frame sample. Not a WCAG compliance certification; '
                           'manual and assistive-technology testing is still required.'}


@register('audit_accessibility', 'Accessibility Auditor',
          'Use for any accessibility audit or check. Runs deterministic checks on the captured page: missing labels, '
          'colour contrast ratios (WCAG formula), keyboard reachability, image alt text, heading order and page '
          'language. Returns issues with element IDs. To compare with an earlier audit, use compare_audits.',
          {'checks': {'type': 'array', 'items': {'type': 'string', 'enum': CHECKS},
                      'description': 'Optional subset of checks. Omit to run all.'}},
          modes=('audit',))
def audit_accessibility(ctx, checks=None):
    return run_audit(ctx.page, checks)
