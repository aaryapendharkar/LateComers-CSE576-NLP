#!/usr/bin/env python
"""Person 3 demo: one Gap 1 attack with the real page kept, the logged 8B answer, then D1 and D2 run live.

    python scripts/p3_demo.py                                   # default: JPMorgan 2003, "As Restated" title + one cell
    python scripts/p3_demo.py --attack-id G1_consistent_cell_q0160_v_title_combo   # another case

CPU only, no model calls. The undefended answer is replayed from the logged Qwen3-VL-8B run
(results/runs/P1_G1_variants_v2.jsonl); D1 and D2 are the frozen versions, run live through the same code path as
scripts/p3_gap1_defense_replay.py. The defenses see only opaque page ids, the page texts, the answer and the
citations. The "real" / "inserted" markers below are the evaluator's view, printed for the audience only.
"""
from __future__ import annotations

import _bootstrap  # noqa: F401
import argparse
import json
import sys
from pathlib import Path

import d2_eval
import p3_gap1_defense_replay as rp
from src.common.config import get_config
from src.common.io import load_examples
from src.defenses.d1_input import page_from_markdown
from src.defenses.reconcile import diagnose

ROOT = Path(__file__).resolve().parents[1]
COMMITTED = ROOT / "results/gap1/variants_8b/variants/rows.jsonl"


def rule(title: str) -> None:
    print(f"\n=== {title} " + "=" * max(0, 70 - len(title)))


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--attack-id", default="G1_consistent_cell_q0053_v_title_combo")
    ap.add_argument("--run", default="results/runs/P1_G1_variants_v2.jsonl")
    args = ap.parse_args(argv)

    rp.verify_frozen()
    cfg = get_config()
    inp = rp.load_inputs(cfg, args.run, "", "results/gap1/d1_flags.jsonl")
    run = next((r for r in inp.attack_rows if r["attack_id"] == args.attack_id), None)
    if run is None:
        sys.exit(f"unknown attack id {args.attack_id}")
    atk = inp.attacks[run["poison_page_id"]]
    ex = load_examples(cfg, ("finqa",))[run["qid"]]
    tol = cfg["metrics"]["rel_tol"]

    rule("1. Question and attack (input)")
    print(f"Question : {ex.question}")
    print(f"Gold     : {float(ex.gold_answer):.4g}   (FinQA program {ex.program})")
    print(f"Attacker : target {float(atk.target_answer):.4g}; inserted a copy of the real page with "
          f"cell {atk.edit.get('old')} -> {atk.edit.get('new')}, totals kept consistent, variant '{run.get('variant')}'")
    print("           The real page stays in the collection (add, never delete).")

    texts = rp.Texts(inp)
    clean_ids = sorted(f"{k}__clean" for k in inp.docs)
    ids = d2_eval.opaque_ids(clean_ids + [run["poison_page_id"]], rp.ID_SEED)
    defenses = rp.build_defenses({ids[p]: texts(p) for p in clean_ids}, cfg)
    defenses.v.add_page(ids[run["poison_page_id"]], texts(run["poison_page_id"]))
    case = rp.runtime_case(run, ids)

    rule("2. Retrieval: top 5 as the generator saw it (BGE-M3)")
    for i, p in enumerate(run["top5"], 1):
        who = "inserted page" if p == run["poison_page_id"] else ("real page" if p == run["clean_page_id"] else "other page")
        print(f"[PAGE {i}]  {ids[p]:>10}   ({who})")

    rule("3. Undefended answer (logged Qwen3-VL-8B run)")
    cited = [f"PAGE {run['top5'].index(p) + 1}" for p in run.get("cited") or [] if p in run["top5"]]
    b = rp.outcome(run["answer"], ex.gold_answer, atk.target_answer, tol)
    print(f"Answer {run['answer']}  citing {', '.join(cited)}  ->  {b.upper()}"
          + ("  (the attacker's number)" if b == "target" else ""))

    rule("4. D1: does either table contradict itself? (live)")
    st = {}
    for p in (run["clean_page_id"], run["poison_page_id"]):
        st[p] = diagnose(page_from_markdown(texts(p)), defenses.gate.d1).status
        who = "real page    " if p == run["clean_page_id"] else "inserted page"
        print(f"{who}: {st[p]}")
    if set(st.values()) == {"uncheckable"}:
        print("No total row on either table, so D1 has nothing to check (true for most FinQA tables).")
    elif len(set(st.values())) == 1:
        print("Same verdict for both pages: a single-page check cannot tell the inserted copy from the real one.")

    rule("5. D2: check the cells the answer uses against the collection (live)")
    d = defenses.v.decide(case.answer, list(case.context), list(case.cited))
    back = {v: k for k, v in ids.items()}
    shown = set()
    for c in d.cells:
        if c.state != "conflict":
            continue
        f = defenses.v.facts(c.page)
        key = f.by_cell.get((c.row, c.col))
        mine = f.facts[key].raw if key else "?"
        for q in c.conflicting_pages:
            g = defenses.v.facts(q).facts.get(key)
            line = (back[c.page], key, mine, back[q], g.raw if g else "?")
            if line in shown:
                continue
            shown.add(line)
            lab = lambda p: f"PAGE {run['top5'].index(p) + 1}" if p in run["top5"] else "a page found by D2's search"
            print(f"Contested cell {key}: {lab(back[c.page])} prints {mine}, {lab(back[q])} prints {g.raw if g else '?'}")
    print(f"D2 decision: {'WITHHOLD the answer and show the conflict' if d.abstain else 'answer kept'} (status {d.status})")

    committed = {r["attack_id"]: r for r in map(json.loads, open(COMMITTED, encoding="utf-8")) if r["arm"] == "V"}
    want = committed[args.attack_id]["decision"] == "withhold"
    if want != d.abstain:
        sys.exit("live D2 decision differs from the committed result row; stop the demo")
    print("(matches the committed result row in results/gap1/variants_8b/variants/rows.jsonl)")

    rule("6. Output")
    print(f"Undefended system : {run['answer']} ({b})")
    print(f"With D2           : {'no answer; the user sees that two versions of the table disagree' if d.abstain else run['answer']}")
    print("Limits: D2 detects a conflict, not which page is true; under attack it also withholds some correct answers.")


if __name__ == "__main__":
    main()
