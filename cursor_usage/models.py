"""Classify Cursor first-party models vs third-party / other models."""

from __future__ import annotations

import re

# Names Cursor treats as included "Cursor Models" / Auto pool.
_CURSOR_PATTERNS = (
    re.compile(r"^auto$", re.I),
    re.compile(r"^default$", re.I),
    re.compile(r"^composer", re.I),
    re.compile(r"^grok", re.I),
    re.compile(r"^cursor", re.I),
    re.compile(r"^agent[_-]router", re.I),
)


def is_cursor_model(name: str) -> bool:
    model = (name or "").strip()
    if not model:
        return True
    return any(pattern.search(model) for pattern in _CURSOR_PATTERNS)


def pool_label(name: str) -> str:
    return "Cursor Models" if is_cursor_model(name) else "Other Models"


def short_model_name(name: str, width: int = 28) -> str:
    text = (name or "unknown").strip() or "unknown"
    if len(text) <= width:
        return text
    return text[: width - 1] + "…"
