"""Form Validator: native validity flags and known-rule checks. Never reads typed values."""
import re
from .registry import register
from .page_inspector import fields

# label keyword -> expected input type (a cross-field rule we can check from metadata alone)
FORMAT_HINTS = [
    (re.compile(r'e-?mail', re.I), 'email'),
    (re.compile(r'phone|mobile|\btel\b', re.I), 'tel'),
    (re.compile(r'date of birth|\bdob\b', re.I), 'date'),
    (re.compile(r'website|\burl\b', re.I), 'url'),
]


@register('validate_form', 'Form Validator',
          'Use to find what is missing or wrong in a form: required fields that are still empty, fields the browser marks '
          'invalid, format mismatches, input types that do not match their label, and document upload '
          'requirements (accepted file types). It never reads what the user typed.',
          {}, modes=('assist', 'audit'))
def validate_form(ctx):
    f = fields(ctx.page)
    def name(c):
        return c.get('label') or f"unlabelled {c.get('type') or c.get('tag')} ({c.get('id')})"
    required = [c for c in f if c.get('required')]
    result = {
        'total_fields': len(f),
        'required_fields': [name(c) for c in required],
        'required_but_empty': [{'id': c['id'], 'label': name(c)} for c in required if c.get('missing')],
        'invalid_fields': [{'id': c['id'], 'label': name(c)} for c in f if c.get('invalid') and not c.get('missing')],
        'format_errors': [{'id': c['id'], 'label': name(c), 'expected_type': c.get('type')} for c in f if c.get('formatError')],
        'unlabelled_fields': [c['id'] for c in f if not c.get('label')],
        'document_requirements': [{'id': c['id'], 'label': name(c), 'accepted_types': c.get('upload') or 'any',
                                   'required': bool(c.get('required'))} for c in f if c.get('type') == 'file'],
        'type_mismatches': [],
    }
    for c in f:
        if c.get('tag') != 'input' or not c.get('label'):
            continue
        for pattern, expected in FORMAT_HINTS:
            if pattern.search(c['label']) and c.get('type') not in (expected, 'file'):
                result['type_mismatches'].append({'id': c['id'], 'label': c['label'],
                                                  'current_type': c.get('type') or 'text', 'suggested_type': expected})
                break
    result['ready_to_submit'] = not (result['required_but_empty'] or result['invalid_fields'] or result['format_errors'])
    result['limitations'] = ('Uses browser validity flags and field metadata only. Typed values are never read; '
                             'server-side rules are unknown. AccessBridge never submits forms.')
    return result
