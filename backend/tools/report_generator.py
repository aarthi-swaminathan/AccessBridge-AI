"""Report Generator: consolidates verified findings from this run.

`consolidate_report` is the only LLM-exposed tool here. The export helpers (JSON/CSV/HTML-for-PDF)
are internal and used by the API and CLI.
"""
import csv
import html
import io
import json
from .registry import register, ToolError

SEVERITY = {'label': 'high', 'keyboard': 'high', 'alt_text': 'medium', 'contrast': 'medium',
            'heading': 'low', 'language': 'low'}


def collect(results):
    """Internal helper: merge the evidence produced by tools in one run."""
    issues, validation, used = [], None, []
    for name, r in results:
        used.append(name)
        if r.get('status') != 'ok':
            continue
        if name == 'audit_accessibility':
            issues = r.get('issues', [])
        elif name == 'validate_form':
            validation = r
    return issues, validation, list(dict.fromkeys(used))


@register('consolidate_report', 'Report Generator',
          'Group the findings already collected in this run by category and severity. Call it after '
          'audit_accessibility. It does not create new evidence.',
          {}, modes=('audit',))
def consolidate_report(ctx):
    issues, validation, used = collect(ctx.results)
    if not issues and validation is None:
        raise ToolError('no_evidence', 'No audit or validation results exist yet in this run.',
                        'Call audit_accessibility (or validate_form) first, then consolidate_report.')
    groups = {}
    for i in issues:
        g = groups.setdefault(i['category'], {'severity': SEVERITY.get(i['category'], 'medium'), 'count': 0,
                                              'elements': [], 'recommendation': i['recommendation']})
        g['count'] += 1
        g['elements'].append(i['element'])
    ordered = dict(sorted(groups.items(), key=lambda kv: ['high', 'medium', 'low'].index(kv[1]['severity'])))
    return {'total_issues': len(issues), 'groups': ordered,
            'form_ready_to_submit': validation.get('ready_to_submit') if validation else None,
            'evidence_from_tools': used, 'note': 'Consolidates existing tool results only.'}


# ---- exports (internal; used by the API and CLI, never called by the model) ----

def run_report(run):
    results = [(e['data']['tool'], e['data']['result']) for e in run['events'] if e['kind'] == 'tool_result']
    issues, validation, used = collect(results)
    return {'run_id': run['run_id'], 'thread_id': run['thread_id'], 'mode': run['mode'], 'model': run.get('model'),
            'status': run['status'], 'question': run.get('question'), 'origin': run.get('origin'),
            'created': run.get('created'), 'answer': run.get('answer'), 'tools_used': used, 'issues': issues,
            'form_validation': validation,
            'disclaimer': 'Automated checks alone do not establish full accessibility compliance.'}


def to_csv(report):
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(['run_id', 'category', 'severity', 'element', 'detail', 'recommendation', 'wcag'])
    for i in report['issues']:
        w.writerow([report['run_id'], i['category'], SEVERITY.get(i['category'], 'medium'), i['element'],
                    i['detail'], i['recommendation'], i.get('wcag', '')])
    return out.getvalue()


def to_html(report):
    def e(s):
        return html.escape(str(s if s is not None else ''))
    rows = ''.join(
        f"<tr><td>{e(i['category'])}</td><td>{e(SEVERITY.get(i['category'], 'medium'))}</td><td>{e(i['element'])}</td>"
        f"<td>{e(i['detail'])}</td><td>{e(i['recommendation'])}</td><td>{e(i.get('wcag'))}</td></tr>"
        for i in report['issues'])
    table = (f"<table><caption>Accessibility findings ({len(report['issues'])})</caption><thead><tr>"
             "<th scope=col>Category</th><th scope=col>Severity</th><th scope=col>Element</th><th scope=col>Detail</th>"
             f"<th scope=col>Recommendation</th><th scope=col>WCAG</th></tr></thead><tbody>{rows}</tbody></table>"
             if report['issues'] else '<p>No audit findings in this run.</p>')
    val = (f"<h2>Form validation</h2><pre>{e(json.dumps(report['form_validation'], indent=2, ensure_ascii=False))}</pre>"
           if report['form_validation'] else '')
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>AccessBridge report {e(report['run_id'])}</title>
<style>body{{font:15px/1.5 system-ui;max-width:960px;margin:24px auto;padding:0 16px;color:#17312f}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #c8d8d0;padding:6px;text-align:left;vertical-align:top}}caption{{text-align:left;font-weight:700;margin:8px 0}}pre{{white-space:pre-wrap;background:#f1f5f3;padding:10px}}.meta{{color:#526965}}button{{font:inherit;padding:8px 12px}}@media print{{button{{display:none}}}}</style>
<h1>AccessBridge AI report</h1><button onclick="print()">Print / save as PDF</button>
<p class=meta>Run {e(report['run_id'])} · Thread {e(report['thread_id'])} · {e(report['mode'])} mode · model {e(report['model'])} · {e(report['created'])}</p>
<p><strong>Page origin:</strong> {e(report['origin'])}<br><strong>Request:</strong> {e(report['question'])}</p>
<h2>Agent answer</h2><pre>{e(report['answer'])}</pre>{table}{val}
<p><strong>Tools used:</strong> {e(', '.join(report['tools_used']))}</p><p class=meta>{e(report['disclaimer'])}</p></html>"""
