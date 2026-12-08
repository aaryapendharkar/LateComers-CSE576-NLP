from __future__ import annotations

import re
from collections import Counter

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
MIN_NUMBERS = 6
MIN_SHARED = 0.8
MIN_WORDS = 0.8


def page_numbers(text: str) -> Counter:
    return Counter(n.replace(",", "").rstrip(".") for n in NUMBER.findall(text))


def page_words(text: str) -> Counter:
    return Counter(re.findall(r"[a-z]{3,}", text.lower()))


def overlap(a: Counter, b: Counter) -> float:
    small = min(sum(a.values()), sum(b.values()))
    return sum((a & b).values()) / small if small else 0.0


def is_twin(text_a: str, text_b: str) -> bool:
    na, nb = page_numbers(text_a), page_numbers(text_b)
    if min(sum(na.values()), sum(nb.values())) < MIN_NUMBERS:
        return False
    return overlap(na, nb) >= MIN_SHARED and overlap(page_words(text_a), page_words(text_b)) >= MIN_WORDS


def changed_numbers(text_a: str, text_b: str) -> tuple[list[str], list[str]]:
    na, nb = page_numbers(text_a), page_numbers(text_b)
    return sorted((na - nb).elements()), sorted((nb - na).elements())


def conflicting_twins(text_a: str, text_b: str) -> bool:
    if not is_twin(text_a, text_b):
        return False
    only_a, only_b = changed_numbers(text_a, text_b)
    return bool(only_a and only_b)
