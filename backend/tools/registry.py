"""LLM-exposed tool registry: schemas, name/argument validation, safe normalization, dispatch.

Only functions registered here are callable by the model. Session management, IDs, logging and
database access live outside this package on purpose.
"""
import json
from dataclasses import dataclass, field
from typing import Callable


class ToolError(Exception):
    """Structured, model-readable tool error."""

    def __init__(self, code, message, hint):
        super().__init__(message)
        self.code, self.message, self.hint = code, message, hint

    def as_result(self):
        return {'status': 'error', 'error_code': self.code, 'message': self.message, 'how_to_fix': self.hint}


@dataclass
class ToolContext:
    page: dict                       # the authorized snapshot captured by the extension
    prior_audit: dict | None = None  # most recent audit of the same origin earlier in this thread
    results: list = field(default_factory=list)  # (tool_name, result) pairs from this run


@dataclass
class Tool:
    name: str
    group: str
    description: str
    properties: dict
    func: Callable
    modes: tuple

    def schema(self):
        return {'type': 'function', 'function': {
            'name': self.name, 'description': self.description,
            'parameters': {'type': 'object', 'properties': self.properties, 'required': [],
                           'additionalProperties': False}}}


REGISTRY: dict[str, Tool] = {}


def register(name, group, description, properties, modes):
    def deco(fn):
        REGISTRY[name] = Tool(name, group, description, properties, fn, tuple(modes))
        return fn
    return deco


def available(mode):
    return [t for t in REGISTRY.values() if mode in t.modes]


def schemas(mode):
    return [t.schema() for t in available(mode)]


def normalize_name(raw, mode):
    names = [t.name for t in available(mode)]
    if not isinstance(raw, str) or not raw.strip():
        raise ToolError('missing_tool_name', 'The tool call had no tool name.', f'Call one of: {", ".join(names)}.')
    n = raw.strip().split('.')[-1].lower().replace('-', '_').replace(' ', '_')
    if n in names:
        return n
    if n in REGISTRY:
        raise ToolError('tool_not_in_mode', f'Tool "{n}" is not available in {mode} mode.',
                        f'Use one of: {", ".join(names)}.')
    raise ToolError('unknown_tool', f'There is no tool named "{raw}".', f'Use one of: {", ".join(names)}.')


def normalize_args(tool: Tool, raw):
    """Return (normalized_args, warnings).

    Unknown keys such as a hallucinated `url` or `page` are dropped: tools always use the authorized
    snapshot and URLs are never fetched. Values that cannot be safely coerced raise a ToolError that
    lists the valid values, so the model can retry.
    """
    warnings = []
    if raw in (None, '', []):
        raw = {}
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raise ToolError('arguments_not_json', 'Arguments were not valid JSON.',
                            'Send an object such as {} or omit arguments.')
    if not isinstance(raw, dict):
        raise ToolError('arguments_not_object', 'Arguments must be a JSON object.',
                        'Send {} or an object with the documented fields.')
    out = {}
    for key, value in raw.items():
        spec = tool.properties.get(key)
        if spec is None:
            warnings.append(f'Ignored unsupported argument "{key}". This tool always uses the page snapshot '
                            'the user authorized; it never opens URLs.')
            continue
        if value in (None, ''):
            continue
        out[key] = _coerce(tool.name, key, spec, value)
    return out, warnings


def _coerce(tool, key, spec, value):
    t = spec.get('type')
    if t == 'string':
        value = value if isinstance(value, str) else str(value)
        if 'enum' in spec:
            match = [e for e in spec['enum'] if e.lower() == value.strip().lower()]
            if not match:
                raise ToolError('invalid_argument', f'"{key}" must be one of {spec["enum"]}; got "{value}".',
                                f'Retry {tool} with a listed value or omit "{key}".')
            value = match[0]
        return value
    if t == 'integer':
        try:
            value = int(value)
        except (TypeError, ValueError):
            raise ToolError('invalid_argument', f'"{key}" must be an integer; got {value!r}.',
                            f'Retry {tool} with a number or omit "{key}".')
        return max(spec.get('minimum', value), min(spec.get('maximum', value), value))
    if t == 'array':
        if isinstance(value, str):
            value = [v.strip() for v in value.split(',') if v.strip()]
        if not isinstance(value, list):
            raise ToolError('invalid_argument', f'"{key}" must be a list.', f'Retry {tool} with a list or omit "{key}".')
        allowed = spec.get('items', {}).get('enum')
        if allowed:
            lowered = {a.lower(): a for a in allowed}
            bad = [v for v in value if str(v).lower() not in lowered]
            if bad:
                raise ToolError('invalid_argument', f'"{key}" contains unsupported values {bad}; allowed: {allowed}.',
                                f'Retry {tool} with allowed values or omit "{key}".')
            value = list(dict.fromkeys(lowered[str(v).lower()] for v in value))
        return value
    return value


def dispatch(raw_name, raw_args, ctx: ToolContext, mode):
    """Validate, normalize and run one tool. Returns (name, normalized_args, warnings, result)."""
    name = normalize_name(raw_name, mode)
    tool = REGISTRY[name]
    args, warnings = normalize_args(tool, raw_args)
    try:
        result = tool.func(ctx, **args)
    except ToolError:
        raise
    except Exception as e:  # a bug or malformed snapshot must not crash the run
        raise ToolError('tool_failed', f'{name} failed while reading the snapshot: {type(e).__name__}: {e}',
                        'Try a different tool, or answer with the evidence already collected and state this limitation.')
    result = {'status': 'ok', **result}
    if warnings:
        result['argument_warnings'] = warnings
    return name, args, warnings, result
