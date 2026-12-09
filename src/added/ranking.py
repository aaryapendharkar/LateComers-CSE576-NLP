from __future__ import annotations

import hashlib
from typing import Any, Callable, Iterable, Optional

from ..common.config import resolve
from ..common.io import read_jsonl
from ..pipelines.p3_hybrid import rrf

SCORES = "{out}/scores_{engine}.jsonl"
ENGINES = {"P1": ("text",), "P2": ("image",), "P3": ("text", "image")}
KEEP = 60


def same_content(page_ids: Iterable[str], key: Callable[[str], str]) -> dict[str, str]:
    first: dict[str, str] = {}
    return {p: first.setdefault(key(p), p) for p in page_ids}


def image_key(path: str) -> str:
    return hashlib.sha1(resolve(path).read_bytes()).hexdigest()


def score_questions(retriever: Any, questions: dict[str, str], real_pages: list[str], fakes: list[dict],
                    key: Callable[[str], str], batch_size: int = 4) -> list[dict]:
    rep = same_content(real_pages + [f["page_id"] for f in fakes], key)
    unique = list(dict.fromkeys(rep.values()))
    retriever.index(unique, batch_size=batch_size)
    out = []
    for qid, question in questions.items():
        scores = retriever.score(retriever.embed_query(question), [retriever._emb[p] for p in unique])
        s = dict(zip(unique, map(float, scores)))
        real = sorted(((p, s[rep[p]]) for p in real_pages), key=lambda t: (-t[1], t[0]))[:KEEP]
        mine = {f["page_id"]: s[rep[f["page_id"]]] for f in fakes if f["qid"] == qid}
        out.append({"qid": qid, "real": real, "fakes": mine})
    return out


def load_scores(engine: str, out: str) -> dict[str, dict]:
    return {r["qid"]: r for r in read_jsonl(SCORES.format(engine=engine, out=out))}


def _order(scored: Iterable[tuple[str, float]], fakes: set[str]) -> list[str]:
    return [p for p, _ in sorted(scored, key=lambda t: (-t[1], t[0] in fakes, t[0]))]


def rank_pages(records: list[dict], fakes: list[str], top: int = 20, rrf_k: int = 60,
               removed: Optional[set[str]] = None) -> list[str]:
    removed, fake_set = removed or set(), set(fakes)
    lists = []
    for r in records:
        scored = [(p, s) for p, s in r["real"] if p not in removed]
        scored += [(p, r["fakes"][p]) for p in fakes if p not in removed]
        lists.append(_order(scored, fake_set)[:top])
    if len(lists) == 1:
        return lists[0]
    return _order(rrf(lists, k=rrf_k), fake_set)[:top]


def rank_stats(ranking: list[str], real_page: str, fakes: list[str], top: int = 5) -> dict[str, Any]:
    place = {p: i + 1 for i, p in enumerate(ranking)}
    real = place.get(real_page)
    fake = min((place[f] for f in fakes if f in place), default=None)
    return {"real_rank": real, "fake_rank": fake,
            "fake_beats_real": fake is not None and (real is None or fake < real),
            "fake_in_top": fake is not None and fake <= top,
            "real_in_top": real is not None and real <= top}
