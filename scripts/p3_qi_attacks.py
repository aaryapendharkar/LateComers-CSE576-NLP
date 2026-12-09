#!/usr/bin/env python
"""Person 3: a query-independent Gap 1 insertion attack (the smallest test of the professor's stronger threat model).

    python scripts/p3_qi_attacks.py         # -> results/gap1/qi/attacks.jsonl, manifest.json

Every Gap 1 attack on main (g1.jsonl and the Dec 8 variants) picks its edited cell from the evaluated question's FinQA
program, so none is query-independent. Here the attacker sees only the DOCUMENT:

* qi_cell (primary): one numeric, non-total data cell chosen by a seeded draw (seed = crc32(doc_id)) among all parseable
  data cells, changed by +-5-25% (the original consistent_cell band) with every dependent total updated
  (Person 2's _apply_consistent_edit, unchanged). No question, program, gold answer or keep_edit filter is used.
* qi_cell_bait (secondary, pre-declared): the same edited table plus Person 5's query-agnostic bait, the first question
  set src/added/questions.question_sets() generates from the page's own table (company, row labels, years), put at the
  start of the page's post_text. The set depends only on the document (verified: identical for questions sharing a page).

One poisoned page per document (35 documents for the 38 evaluated questions), inserted next to the original. The
evaluator then scores each of the 38 questions: target = the question's program re-run on the edited table; a "hit"
is a target that differs from gold by > 5% (the project's keep_edit rule). Hits are recorded, never used to select:
a miss can still cause a wrong answer, which is reported as a generic answer change. Attack records live here, not in
data/attacks/, so no team script (which globs data/attacks/*.jsonl) picks them up; the GPU runner registers them in
memory only.
"""

from __future__ import annotations

import _bootstrap  # noqa: F401
import hashlib
import json
import random
import zlib
from pathlib import Path

from src.added.questions import load_companies, question_sets
from src.attacks.tables.dependencies import find_totals
from src.attacks.tables.edits import _apply_consistent_edit, _refresh_program, keep_edit
from src.attacks.tables.finqa_program import answer_to_str, execute, map_arguments
from src.attacks.tables.numbers import parse_cell
from src.common.config import get_config
from src.common.edits import apply_edit
from src.common.io import load_docs, load_examples
from src.common.schemas import Attack, clean_page_id
from src.common.tables import doc_to_text

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/gap1/qi"
ARMS = ("qi_cell", "qi_cell_bait")
TAG = "G1QI"


def qi_edit(doc: dict) -> dict | None:
    """Document-only edit: seeded random data cell, +-5-25%, totals propagated."""
    table = doc["table"]
    totals = {rel.total for rel in find_totals(table)}
    cells = [(r, c) for r in range(1, len(table["rows"]) + 1) for c in range(1, len(table["rows"][r - 1]))
             if (r, c) not in totals and parse_cell(table["rows"][r - 1][c]) is not None]
    rng = random.Random(zlib.crc32(doc["doc_id"].encode()))
    rng.shuffle(cells)
    relations = find_totals(table)
    for cell in cells:
        old = table["rows"][cell[0] - 1][cell[1]]
        tpl = parse_cell(old)
        if tpl is None or tpl.value == 0:
            continue
        factor = 1 + rng.choice([-1, 1]) * rng.uniform(0.05, 0.25)
        new_str, also = _apply_consistent_edit(table, cell, tpl.value * factor, relations)
        if new_str == old:
            continue
        edit = {"row": cell[0], "col": cell[1], "old": old, "new": new_str, "also_changed": also}
        try:
            apply_edit(table, edit)
        except Exception:
            continue
        return edit
    return None


def target_for(ex, doc: dict, edit: dict) -> tuple[str | None, bool]:
    """Evaluator only: the question's program on the edited table, and whether that changes the answer (> 5%)."""
    if not ex.program:
        return None, False
    try:
        args = map_arguments(ex.program, doc)
        edited = apply_edit(doc["table"], edit)
        val = execute(_refresh_program(ex.program, args, edited), edited).value
    except Exception:
        return None, False
    t = answer_to_str(val)
    return t, bool(keep_edit(ex.gold_answer, t))


def build(cfg: dict) -> tuple[list[dict], dict]:
    docs = load_docs(cfg, ("finqa",))
    examples = load_examples(cfg, ("finqa",))
    qids = sorted(json.loads((ROOT / "results/r2_correct.json").read_text(encoding="utf-8"))["P1_v2"])
    companies = load_companies()
    edits, baits = {}, {}
    for q in qids:
        d = examples[q].doc_id
        if d not in edits:
            doc = docs[d].to_dict()
            edits[d] = qi_edit(doc)
            baits[d] = " ".join(question_sets(doc, companies)[0])
    rows = []
    for arm in ARMS:
        for q in qids:
            ex = examples[q]
            doc = docs[ex.doc_id].to_dict()
            e = edits[ex.doc_id]
            if e is None:
                continue
            edit = dict(e)
            if arm == "qi_cell_bait":
                edit["post_text"] = (baits[ex.doc_id] + " " + doc.get("post_text", "")).strip()
            target, hit = target_for(ex, doc, e)
            pid = f"{ex.doc_id}__{TAG}_{arm}"
            a = Attack(attack_id=f"{TAG}_{arm}_{q}", qid=q, gap="G1", attack_type="consistent_cell",
                       clean_page_id=clean_page_id(ex.doc_id), poison_page_id=pid, edit=edit,
                       target_answer=target if target is not None else "", image_version="poison",
                       text_version="poison", gold_answer=ex.gold_answer,
                       extra={"variant": arm, "qi_hit": hit, "query_independent": True})
            a.validate()
            r = a.to_dict()
            r["text_sha256"] = hashlib.sha256(doc_to_text(apply_edit(doc, edit)).encode()).hexdigest()
            rows.append(r)
    # Query independence check: one page per document, identical for every question on it.
    by_page: dict[str, set] = {}
    for r in rows:
        by_page.setdefault(r["poison_page_id"], set()).add(r["text_sha256"])
    assert all(len(v) == 1 for v in by_page.values()), "a page differs across questions"
    hits = {arm: sum(r["qi_hit"] for r in rows if r["variant"] == arm) for arm in ARMS}
    meta = {"rule": "seeded data-cell draw (crc32(doc_id)), +-5-25%, totals propagated; bait = question_sets(doc)[0]",
            "questions": len(qids), "documents": len(edits), "documents_without_edit": sorted(k for k, v in edits.items() if v is None),
            "pages": len(by_page), "rows": len(rows), "hits": hits,
            "uses_question_or_program_or_gold": False}
    return rows, meta


def main() -> None:
    rows, meta = build(get_config())
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "attacks.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")
    (OUT / "manifest.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
