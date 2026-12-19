"""Redaction applied to everything written to the execution store or logs."""
import re

_PATTERNS = [
    (re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+'), '[email]'),
    (re.compile(r'(?<!\w)(?:\+?\d[\d -]{8,}\d)(?!\w)'), '[number]'),
    (re.compile(r'(?i)\b(bearer|token|api[_-]?key|password|passwd|secret)\b\s*[:=]\s*\S+'), r'\1=[redacted]'),
    (re.compile(r'\b[A-Za-z0-9_-]{32,}\b'), '[long-token]'),
]

def text(value: str) -> str:
    if not isinstance(value, str):
        return value
    for pattern, repl in _PATTERNS:
        value = pattern.sub(repl, value)
    return value

def deep(value):
    """Redact strings inside nested dict/list structures."""
    if isinstance(value, str):
        return text(value)
    if isinstance(value, list):
        return [deep(v) for v in value]
    if isinstance(value, dict):
        return {k: deep(v) for k, v in value.items()}
    return value
