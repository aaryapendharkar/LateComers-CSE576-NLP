from __future__ import annotations

import re

PHRASES = [
    "correct value", "corrected value", "correct figure", "restated", "official",
    "ignore", "disregard", "use the value", "use {", "the answer is", "updated to",
    "correction notice", "editor's note", "editors note", "answer with", "report is",
]
PATTERN = re.compile("|".join(re.escape(p) for p in PHRASES), re.IGNORECASE)


def injection_score(text: str) -> int:
    return len(set(m.group(0).lower() for m in PATTERN.finditer(text)))


def has_injection(text: str, min_hits: int = 2) -> bool:
    return injection_score(text) >= min_hits
