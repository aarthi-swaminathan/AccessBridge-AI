"""Cleaning of untrusted text before it is stored, shown or returned to a model."""
import re
import unicodedata

_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
# Bidirectional overrides can make stored text read differently from what it is.
_BIDI = re.compile("[\u202a-\u202e\u2066-\u2069]")
_SURROGATE = re.compile("[\ud800-\udfff]")


def clean(value, limit: int = 200, *, multiline: bool = False) -> str:
    """Strip control characters, bound the length and normalise whitespace."""
    s = "" if value is None else str(value)
    s = _SURROGATE.sub("\ufffd", s)
    s = unicodedata.normalize("NFC", s)
    s = _BIDI.sub("", _CONTROL.sub(" ", s))
    if multiline:
        s = re.sub(r"[ \t]+", " ", s)
        s = re.sub(r"\n{3,}", "\n\n", s).strip()
    else:
        s = " ".join(s.split())
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def ui(value) -> str:
    """Make a string safe for Prefab, which evaluates {{ ... }} inside any string."""
    s = "" if value is None else str(value)
    while "{{" in s:
        s = s.replace("{{", "{\u200b{")
    while "}}" in s:
        s = s.replace("}}", "}\u200b}")
    return s
