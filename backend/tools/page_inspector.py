"""Page Inspector: DOM metadata extraction from the authorized snapshot (never field values)."""
from .registry import register

FORM_TAGS = ('input', 'select', 'textarea')


def fields(page):
    """Internal helper: enabled form fields with metadata only."""
    return [c for c in page.get('controls', []) if c.get('tag') in FORM_TAGS and not c.get('disabled')]


def field_summary(c):
    keep = ('id', 'tag', 'type', 'label', 'required', 'autocomplete', 'upload', 'hint')
    return {k: c.get(k) for k in keep if c.get(k) not in (None, '', False)}


@register('inspect_page', 'Page Inspector',
          'List what is on the captured page: title, language, form fields (labels, types, required), buttons, '
          'headings and image count. Structure only: it does not check accessibility, validate the form or return '
          'the page text.',
          {'section': {'type': 'string', 'enum': ['all', 'form', 'structure'],
                       'description': 'form = fields and buttons; structure = headings and images; all = both (default).'}},
          modes=('assist', 'audit'))
def inspect_page(ctx, section='all'):
    p = ctx.page
    out = {'title': p.get('title', ''), 'language': p.get('lang') or 'not declared', 'origin': p.get('origin', '')}
    if section in ('all', 'form'):
        f = fields(p)
        out['field_count'] = len(f)
        out['form_fields'] = [field_summary(c) for c in f]
        out['buttons'] = [{'id': c['id'], 'label': c.get('label') or '(no accessible name)', 'role': c.get('role') or c.get('tag')}
                          for c in p.get('controls', []) if c.get('tag') == 'button' or c.get('role') == 'button']
    if section in ('all', 'structure'):
        out['headings'] = [f"H{h.get('level')}: {h.get('text', '')}" for h in p.get('headings', [])][:30]
        out['image_count'] = len(p.get('images', []))
        out['link_count'] = sum(1 for c in p.get('controls', []) if c.get('tag') == 'a')
    return out
