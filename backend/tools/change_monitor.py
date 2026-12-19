"""Change Monitor: compares the current audit with the previous audit of the same origin in this thread.

Scheduling (every 15 minutes) and notifications are handled by the extension's service worker.
"""
from .registry import register
from .accessibility_auditor import run_audit


def signature(issue):
    return f"{issue['category']}|{issue['element']}"


@register('compare_audits', 'Change Monitor',
          'Use when the user asks what changed or to recheck/compare. Compares accessibility issues on the captured page with the previous audit of the same site in this '
          'conversation. Reports new issues and issues no longer observed. Use it for rechecks and monitoring.',
          {}, modes=('audit',))
def compare_audits(ctx):
    now = run_audit(ctx.page)
    if ctx.prior_audit is None:
        return {'baseline': True, 'current_issue_count': now['issue_count'], 'issues_by_category': now['issues_by_category'],
                'message': 'No earlier audit of this site in this conversation; this result is the baseline.'}
    old = {signature(i): i for i in ctx.prior_audit.get('issues', [])}
    new = {signature(i): i for i in now['issues']}
    added = [new[k] for k in new if k not in old]
    gone = [old[k] for k in old if k not in new]
    return {'baseline': False, 'previous_issue_count': len(old), 'current_issue_count': len(new),
            'change': len(new) - len(old), 'changed': bool(added or gone),
            'new_issues': added, 'no_longer_observed': gone,
            'limitations': 'Element IDs come from a sampled snapshot and may shift when the layout changes; '
                           'an issue no longer observed is not proof of a fix.'}
