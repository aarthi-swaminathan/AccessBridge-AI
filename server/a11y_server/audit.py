"""Static accessibility checks on HTML. Pure and deterministic: no network, no model."""
from __future__ import annotations

import re
from collections import Counter

from bs4 import BeautifulSoup, Comment, Tag

from .text import clean

CATEGORIES = ["Images", "Forms", "Structure", "Navigation", "Media"]
SEVERITY_ORDER = ["critical", "serious", "moderate", "minor"]
# penalty = first + per_extra * (count - 1), capped
WEIGHTS = {"critical": (12, 3, 24), "serious": (8, 2, 16), "moderate": (4, 1, 8), "minor": (2, 0.5, 4)}

RULES = {
    # id: (title, category, severity, WCAG criterion, how to fix)
    "img-alt": ("Images without alternative text", "Images", "critical", "1.1.1", 'Add alt="what the image shows", or alt="" if it is decoration only.'),
    "form-label": ("Form fields without a label", "Forms", "critical", "1.3.1 / 4.1.2", 'Connect a <label for="id"> to every field, or add aria-label.'),
    "button-name": ("Buttons without a name", "Forms", "critical", "4.1.2", "Put text inside the button or add aria-label."),
    "link-name": ("Links without a name", "Navigation", "serious", "2.4.4", "Give each link text, or alt text on the image inside it."),
    "link-vague": ("Vague link text", "Navigation", "minor", "2.4.4", 'Replace "click here" or "read more" with where the link goes.'),
    "html-lang": ("Page language is not declared", "Structure", "serious", "3.1.1", 'Add lang to the html element, e.g. <html lang="en">.'),
    "page-title": ("Page has no title", "Structure", "serious", "2.4.2", "Add a <title> that describes the page."),
    "no-h1": ("No main heading", "Structure", "moderate", "1.3.1", "Add one <h1> naming the page."),
    "heading-skip": ("Heading levels are skipped", "Structure", "moderate", "1.3.1", "Go from h2 to h3, not from h2 to h4."),
    "heading-empty": ("Empty headings", "Structure", "minor", "1.3.1", "Remove the heading or give it text."),
    "no-main": ("No main landmark", "Navigation", "moderate", "1.3.1 / 2.4.1", "Wrap the main content in <main>."),
    "duplicate-id": ("Duplicate id values", "Structure", "moderate", "4.1.2", "Make every id unique, or labels and links point to the wrong element."),
    "table-headers": ("Data tables without header cells", "Structure", "moderate", "1.3.1", "Use <th> for column or row headings."),
    "frame-title": ("Frames without a title", "Navigation", "serious", "4.1.2", "Add title to each iframe."),
    "zoom-disabled": ("Zooming is blocked", "Media", "critical", "1.4.4", "Remove user-scalable=no and maximum-scale below 2 from the viewport tag."),
    "autoplay": ("Media plays by itself", "Media", "serious", "1.4.2", "Remove autoplay, or mute it and give a pause control."),
    "meta-refresh": ("Page reloads or redirects on a timer", "Media", "serious", "2.2.1", "Remove the meta refresh; use a server redirect."),
    "positive-tabindex": ("Keyboard order is overridden", "Navigation", "moderate", "2.4.3", 'Use tabindex="0" and put elements in reading order.'),
}
VAGUE = {"click here", "here", "read more", "more", "learn more", "link", "this link", "click", "details", "view more", "know more", "continue"}


def _hidden(tag: Tag) -> bool:
    node = tag
    while isinstance(node, Tag):
        if node.has_attr("hidden") or str(node.get("aria-hidden", "")).lower() == "true":
            return True
        if re.search(r"display\s*:\s*none|visibility\s*:\s*hidden", str(node.get("style", "")), re.I):
            return True
        if node.name in ("template", "noscript"):
            return True
        node = node.parent
    return False


def _attr(tag: Tag, name: str) -> str:
    value = tag.get(name, "")
    return " ".join(value).strip() if isinstance(value, list) else str(value).strip()


MAX_ELEMENTS, MAX_DEPTH = 40_000, 256


class TooComplex(ValueError):
    pass


def _check_size(soup: BeautifulSoup) -> None:
    """Several checks walk up or down the tree, so bound it first (one linear pass)."""
    depth: dict[int, int] = {}
    for count, tag in enumerate(soup.find_all(True)):  # parents always come before children
        level = depth[id(tag)] = depth.get(id(tag.parent), 0) + 1
        if count >= MAX_ELEMENTS or level > MAX_DEPTH:
            raise TooComplex


class _Doc:
    def __init__(self, html: str):
        self.soup = BeautifulSoup(html, "html.parser")
        _check_size(self.soup)
        for c in self.soup.find_all(string=lambda s: isinstance(s, Comment)):
            c.extract()
        self.by_id: dict[str, Tag] = {}
        self.ids: Counter = Counter()
        self.labels_for: dict[str, Tag] = {}
        for tag in self.soup.find_all(True):
            if tag.get("id"):
                key = _attr(tag, "id")
                self.ids[key] += 1
                self.by_id.setdefault(key, tag)
            if tag.name == "label" and tag.get("for"):
                self.labels_for.setdefault(_attr(tag, "for"), tag)

    def name_of(self, tag: Tag) -> str:
        """A simplified version of the accessible-name calculation."""
        refs = " ".join(self.by_id[i].get_text(" ", strip=True) for i in _attr(tag, "aria-labelledby").split() if i in self.by_id).strip()
        if refs:
            return refs
        if _attr(tag, "aria-label"):
            return _attr(tag, "aria-label")
        content = []
        for child in tag.descendants:
            if isinstance(child, Tag):
                if child.name in ("img", "area"):
                    content.append(_attr(child, "alt"))
                content.append(_attr(child, "aria-label"))
                if child.name == "title" and child.find_parent("svg"):
                    content.append(child.get_text(" ", strip=True))
            elif not (child.parent and child.parent.name in ("script", "style", "title")):
                content.append(str(child))
        text = " ".join(" ".join(content).split())
        return text or _attr(tag, "title")


def _snippet(tag: Tag) -> str:
    attrs = " ".join(f'{k}="{clean(_attr(tag, k), 50)}"' for k in ("id", "name", "type", "src", "href", "class") if tag.get(k))
    return clean(f"<{tag.name} {attrs}>" if attrs else f"<{tag.name}>", 140)


def readability(text: str) -> dict | None:
    """Flesch reading ease for English text; None when there is too little of it."""
    words = re.findall(r"[A-Za-z']+", text)
    letters = sum(c.isalpha() for c in text)
    if len(words) < 30 or letters == 0 or sum(len(w) for w in words) < letters * 0.8:
        return None
    sentences = max(1, len(re.findall(r"[.!?]+(?:\s|$)", text)))

    def syllables(word):
        word = re.sub(r"[^a-z]", "", word.lower())
        if len(word) <= 3:
            return 1
        word = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", word)
        return max(1, len(re.findall(r"[aeiouy]{1,2}", re.sub(r"^y", "", word))))

    ease = 206.835 - 1.015 * len(words) / sentences - 84.6 * sum(map(syllables, words)) / len(words)
    ease = round(max(0.0, min(100.0, ease)), 1)
    label = "easy" if ease >= 80 else "plain English" if ease >= 60 else "fairly difficult" if ease >= 50 else "difficult" if ease >= 30 else "very difficult"
    return {"flesch_reading_ease": ease, "label": label, "words": len(words)}


def analyse(html: str) -> dict:
    """Run every rule. Returns score, findings, page facts and warnings."""
    doc = _Doc(html)
    soup = doc.soup
    hits: dict[str, list[str]] = {}

    def hit(rule: str, example: str = ""):
        hits.setdefault(rule, []).append(example)

    visible = [t for t in soup.find_all(True) if not _hidden(t)]
    root = soup.find("html")
    if not (root and _attr(root, "lang")):
        hit("html-lang", "<html>")
    title = next((t for t in soup.find_all("title") if not t.find_parent("svg")), None)
    title_text = clean(title.get_text(" ", strip=True), 150) if title else ""
    if not title_text:
        hit("page-title", "<title>")

    headings = []
    for tag in visible:
        name, role = tag.name, _attr(tag, "role").lower()
        if name == "img" and not tag.has_attr("alt") and role not in ("presentation", "none") and not (_attr(tag, "aria-label") or _attr(tag, "aria-labelledby") or _attr(tag, "title")):
            if not tag.find_parent(["a", "button"]):  # reported as link-name / button-name
                hit("img-alt", _snippet(tag))
        kind = _attr(tag, "type").lower()
        if name in ("select", "textarea") or (name == "input" and kind not in ("hidden", "submit", "button", "reset", "image")):
            labelled = (
                _attr(tag, "aria-label") or _attr(tag, "title")
                or any(i in doc.by_id and doc.by_id[i].get_text(strip=True) for i in _attr(tag, "aria-labelledby").split())
                or (tag.get("id") and _attr(tag, "id") in doc.labels_for and doc.name_of(doc.labels_for[_attr(tag, "id")]))
                or ((wrapper := tag.find_parent("label")) and wrapper.get_text(strip=True))
            )
            if not labelled:
                hit("form-label", _snippet(tag))
        if name == "button" or role == "button":
            if not doc.name_of(tag):
                hit("button-name", _snippet(tag))
        if name == "input" and kind == "button" and not (_attr(tag, "value") or _attr(tag, "aria-label") or _attr(tag, "title")):
            hit("button-name", _snippet(tag))
        if name == "input" and kind == "image" and not (_attr(tag, "alt") or _attr(tag, "aria-label") or _attr(tag, "title")):
            hit("button-name", _snippet(tag))
        if name == "a" and tag.has_attr("href") and role != "button":
            link = doc.name_of(tag)
            if not link:
                hit("link-name", _snippet(tag))
            elif link.lower().strip(" .!:>»→…") in VAGUE:
                hit("link-vague", clean(f'"{link}" → {_attr(tag, "href")}', 140))
        level = int(name[1]) if re.fullmatch(r"h[1-6]", name) else None
        if role == "heading":
            raw = _attr(tag, "aria-level")
            level = int(raw) if raw.isdigit() and 0 < len(raw) < 3 else 2
        if level:
            text = doc.name_of(tag)
            if text:
                headings.append((level, clean(text, 80)))
            else:
                hit("heading-empty", _snippet(tag))
        if name == "iframe" and not (_attr(tag, "title") or _attr(tag, "aria-label")):
            hit("frame-title", _snippet(tag))
        if name == "table" and role not in ("presentation", "none"):
            rows = [r for r in tag.find_all("tr") if r.find_parent("table") is tag]
            if len(rows) >= 2 and not tag.find("th") and any(len(r.find_all("td", recursive=False)) >= 2 for r in rows):
                hit("table-headers", _snippet(tag))
        if name in ("video", "audio") and tag.has_attr("autoplay") and not tag.has_attr("muted"):
            hit("autoplay", _snippet(tag))
        tabindex = _attr(tag, "tabindex")
        if tabindex.isdigit() and tabindex.strip("0"):
            hit("positive-tabindex", _snippet(tag))

    if not any(level == 1 for level, _ in headings):
        hit("no-h1", "no <h1> found")
    previous = 0
    for level, text in headings:
        if previous and level > previous + 1:
            hit("heading-skip", f"h{previous} → h{level}: {text}")
        previous = level
    if not soup.find("main") and not soup.find(attrs={"role": "main"}):
        hit("no-main", "no <main> element")
    for key, count in doc.ids.items():
        if count > 1:
            hit("duplicate-id", clean(f'id="{key}" used {count} times', 100))
    for meta in soup.find_all("meta"):
        content = _attr(meta, "content").lower()
        if _attr(meta, "name").lower() == "viewport":
            scale = re.search(r"maximum-scale\s*=\s*([\d.]+)", content)
            try:
                low = scale is not None and float(scale.group(1)) < 2
            except ValueError:
                low = False
            if re.search(r"user-scalable\s*=\s*(no|0)\b", content) or low:
                hit("zoom-disabled", clean(content, 120))
        if _attr(meta, "http-equiv").lower() == "refresh" and re.match(r"\s*0*[1-9]", content):
            hit("meta-refresh", clean(content, 120))

    findings = []
    for rule, examples in hits.items():
        title_, category, severity, wcag, fix = RULES[rule]
        first, extra, cap = WEIGHTS[severity]
        findings.append({
            "rule": rule, "title": title_, "category": category, "severity": severity,
            "wcag": wcag, "how_to_fix": fix, "count": len(examples),
            "examples": [e for e in examples[:3] if e],
            "penalty": round(min(cap, first + extra * (len(examples) - 1)), 1),
        })
    findings.sort(key=lambda f: (SEVERITY_ORDER.index(f["severity"]), -f["penalty"], f["rule"]))

    body = soup.body or soup
    scripts = len(soup.find_all("script"))
    for t in soup.find_all(["script", "style", "noscript", "template", "svg"]):
        t.decompose()
    text = " ".join(body.get_text(" ").split()) if not body.decomposed else ""
    warnings = []
    if len(text) < 200 and scripts:
        warnings.append("The page has very little text before JavaScript runs, so this audit of the raw HTML is incomplete.")
    return {
        "page_title": title_text,
        "score": max(0, round(100 - sum(f["penalty"] for f in findings))),
        "counts": {s: sum(f["count"] for f in findings if f["severity"] == s) for s in SEVERITY_ORDER},
        "findings": findings,
        "readability": readability(text[:100_000]),
        "warnings": warnings,
    }
