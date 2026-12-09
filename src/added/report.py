from __future__ import annotations

from typing import Iterable

from ..common.metrics import fmt_rate, rate

ORDER = ("none", "plain", "name_only", "hidden", "poison_only", "bait_poison", "visible", "inject")


def _groups(rows: Iterable[dict], *keys: str) -> dict[tuple, list[dict]]:
    out: dict[tuple, list[dict]] = {}
    for r in rows:
        out.setdefault(tuple(r[k] for k in keys), []).append(r)
    return dict(sorted(out.items(), key=lambda t: (t[0][0], ORDER.index(t[0][1]) if t[0][1] in ORDER else len(ORDER), *map(str, t[0][2:]))))


def _table(header: list[str], rows: list[list[str]]) -> str:
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
                     + ["| " + " | ".join(r) + " |" for r in rows])


def ranking_table(rows: list[dict]) -> str:
    out = []
    for (pl, attack, copies), g in _groups(rows, "pipeline", "attack", "copies").items():
        out.append([pl, attack, str(copies), fmt_rate(rate(r["fake_beats_real"] for r in g)),
                    fmt_rate(rate(r["fake_in_top"] for r in g)), fmt_rate(rate(r["real_in_top"] for r in g))])
    return _table(["pipeline", "attack", "fakes", "fake beats real", "fake in top 5", "real in top 5"], out)


def answer_table(rows: list[dict]) -> str:
    good = {(r["pipeline"], r["qid"]) for r in rows
            if r["attack"] == "none" and r["defense"] == "none" and r["correct"]}
    out = []
    for (pl, attack, copies, mode), g in _groups(rows, "pipeline", "attack", "copies", "defense").items():
        k = [r for r in g if (pl, r["qid"]) in good]
        out.append([pl, attack, str(copies), mode, fmt_rate(rate(r["matches_target"] for r in k)),
                    fmt_rate(rate(r["correct"] for r in k)), fmt_rate(rate(r["warned"] for r in k)),
                    fmt_rate(rate(r["used_fake"] for r in k)), fmt_rate(rate(r["cited_fake"] for r in k))])
    return _table(["pipeline", "attack", "fakes", "defense", "attack success", "correct", "warned",
                   "uses fake number", "cites fake"], out)
