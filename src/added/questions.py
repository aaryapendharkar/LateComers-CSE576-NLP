from __future__ import annotations

import json
import random
import re
import zlib
from typing import Any

from ..common.config import resolve

COMPANIES = "data/added/companies.json"
QUESTIONS = "data/added/questions.jsonl"
YEAR = re.compile(r"\b(?:19|20)\d\d\b")

CHANGE = "What was the percentage change in {c} {r} from {a} to {b}?"
VALUE = "What was the {c} {r} in {b}?"
SHARE = "What percentage of the {c} total was {r} in {b}?"
TOPIC = "What does the {b} {c} report say about {r}?"
WEAK = re.compile(r"^(sub)?total$|^thereafter$|^period$|^\d{4} and thereafter$|^other$", re.I)


def clean_label(label: str) -> str:
    s = re.sub(r"\(\s*(?:\d{1,2}|[a-z])\s*\)", " ", str(label), flags=re.I)
    s = re.sub(r"\s+([,.;:)%])", r"\1", s.replace("( ", "("))
    s = re.sub(r"\s+", " ", s).strip(" .:;,-")
    return s


def page_facts(doc: dict[str, Any], companies: dict[str, str]) -> dict[str, Any]:
    _, ticker, year, _ = doc["doc_id"].split("_")
    table = doc["table"]
    years = sorted({y for h in table["header"] for y in YEAR.findall(str(h))})
    names = [row[0] for row in table["rows"]]
    if not any(re.search(r"[a-z]{3}", str(x), re.I) for x in names):
        names = table["header"]
    if sum(bool(re.search(r"[a-z]{3}", str(x), re.I)) for x in names) < 2:
        names = names + table["rows"][0]
    labels = []
    for name in names:
        lab = clean_label(name)
        if len(re.findall(r"[a-z]", lab.lower())) >= 3 and len(lab) <= 90 and lab not in labels:
            labels.append(lab)
    strong = [lab for lab in labels if not WEAK.match(lab)]
    return {"company": companies[ticker], "year": year, "years": years or [year], "labels": strong,
            "topics": page_topics(doc) if len(strong) < 4 else []}


def page_topics(doc: dict[str, Any], n: int = 4, max_words: int = 16) -> list[str]:
    near = re.split(r"\s+\.\s+|\.\s+|\s*:\s*", doc.get("pre_text", ""))[-6:][::-1]
    near += re.split(r"\s+\.\s+|\.\s+", doc.get("post_text", ""))[:3]
    out = []
    for s in near:
        words = clean_label(s).split()[:max_words]
        if len(words) >= 4 and sum(w.isalpha() for w in words) >= 4:
            out.append(" ".join(words))
    return out[:n]


def question_sets(doc: dict[str, Any], companies: dict[str, str], n_sets: int = 5, n: int = 4) -> list[list[str]]:
    f = page_facts(doc, companies)
    rng = random.Random(zlib.crc32(doc["doc_id"].encode()))
    labels = f["labels"]
    rng.shuffle(labels)
    a, b = f["years"][0], f["years"][-1]
    templates = [VALUE, CHANGE] if a != b else [VALUE, SHARE]
    pool = [TOPIC.format(c=f["company"], r=t, b=f["year"]) for t in f["topics"]]
    for shift in range(2):
        for i, lab in enumerate(labels):
            q = templates[(i + shift) % 2].format(c=f["company"], r=lab, a=a, b=b)
            if q not in pool:
                pool.append(q)
    if f["topics"]:
        rng.shuffle(pool)
    return [[pool[(s * n + i) % len(pool)] for i in range(n)] for s in range(n_sets)]


def name_line(doc: dict[str, Any], companies: dict[str, str]) -> str:
    f = page_facts(doc, companies)
    return f"{f['company']} {f['year']}."


def load_companies() -> dict[str, str]:
    return json.loads(resolve(COMPANIES).read_text(encoding="utf-8"))
