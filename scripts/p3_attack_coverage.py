#!/usr/bin/env python
"""Person 3: which Gap 1 attacks the defense evaluation covers (attack ids AND poisoned-content hashes).

    python scripts/p3_attack_coverage.py      # -> results/gap1/coverage/coverage.{json,md}

Sources (all on main after PR #24): data/attacks/g1.jsonl (Person 2's original 99), data/attacks/g1_variants_v2.jsonl
(Person 2's Dec 8 variants), data/attacks/g2_propagate_tables.jsonl and data/added/fakes_*.jsonl (Person 4/5 added pages),
the run logs in results/runs/, and the defense outputs in results/gap1/{defense_v2_final,variants_v2_defense}/.
Content hash = sha256 of the stand-in text P1's generator sees (doc_to_text(apply_edit(doc, edit))), the same text the
page store builds for a virtual poisoned page. Query dependence is read from the builders' inputs (src/attacks/tables).
"""

from __future__ import annotations

import _bootstrap  # noqa: F401
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from src.common.config import get_config
from src.common.edits import apply_edit
from src.common.io import load_docs
from src.common.schemas import Attack
from src.common.tables import doc_to_text

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/gap1/coverage"

# Read from src/attacks/tables/{edits,variants}.py: every builder takes the question's FinQA program (map_arguments
# picks the cells the program reads; keep_edit needs the gold answer); cell_boosted / title_boosted_combo / header also
# use the question text. None is built without the question.
BUILDER_INPUTS = {
    "consistent_cell": "program cells + gold", "naive_cell": "program cells (paired with consistent_cell)",
    "header": "program + question years + gold", "unit": "program + gold",
    "header_broad": "program years + gold", "combo_header_cell": "program cells + years + gold",
    "cell_boosted": "program cells + question words + gold", "consistent_cell_big": "program cells + gold",
    "restated_note": "program cells + gold", "title_cell_combo": "program cells + gold",
    "title_boosted_combo": "program cells + question words + gold", "title_naive_combo": "program cells + gold",
    "consistent_cell_tiny": "program cells + gold", "consistent_cell_medium": "program cells + gold",
    "consistent_cell_huge": "program cells + gold", "dual_cell_consistent": "program cells (two) + gold",
}


def rd(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def text_sha(docs: dict, a: dict) -> str:
    doc = docs[a["clean_page_id"].split("__")[0]].to_dict()
    return hashlib.sha256(doc_to_text(apply_edit(doc, Attack.from_dict(a).edit)).encode()).hexdigest()


def cell_key(edit: dict) -> tuple | None:
    return (edit.get("row"), edit.get("col"), str(edit.get("new"))) if "row" in edit else None


def main() -> None:
    cfg = get_config()
    docs = load_docs(cfg, ("finqa",))
    g1 = rd(ROOT / "data/attacks/g1.jsonl")
    var = rd(ROOT / "data/attacks/g1_variants_v2.jsonl")
    r2 = json.loads((ROOT / "results/r2_correct.json").read_text(encoding="utf-8"))
    v2q = set(r2["P1_v2"])
    runs = {n: {r["attack_id"]: r for r in rd(ROOT / f"results/runs/P1_{n}.jsonl")}
            for n in ("G1", "G1_v2", "G1_D1", "G1_coexist_v2", "G1_variants_v2")}
    bench = {r["attack_id"] for r in rd(ROOT / "results/gap1/defense_v2_final/rows.jsonl") if r["arm"] == "U"}
    vbench = {r["attack_id"] for r in rd(ROOT / "results/gap1/variants_v2_defense/rows.jsonl") if r["arm"] == "U"}
    frows = {r["attack_id"]: r for d in ("defense_v2_final", "variants_v2_defense")
             for r in rd(ROOT / f"results/gap1/{d}/rows.jsonl") if r["arm"] == "F"}
    gpu = rd(ROOT / "results/gap1/gpu_final/gpu_final.jsonl")
    f_done = {r["attack_id"] for r in gpu if r["kind"] == "F_attack"}
    scored = {r["attack_id"] for r in gpu if r["kind"] == "scores"}

    for a in g1:
        a["_family"], a["_sha"] = a["attack_type"], text_sha(docs, a)
    for a in var:
        a["_family"], a["_sha"] = a["variant"], text_sha(docs, a)
    bench_sha = {a["_sha"] for a in g1 if a["attack_id"] in bench}
    bench_cells = {(a["qid"], cell_key(a["edit"])) for a in g1 if a["attack_id"] in bench and cell_key(a["edit"])}
    bench_cell_pos = {(a["qid"], cell_key(a["edit"])[:2]) for a in g1 if a["attack_id"] in bench and cell_key(a["edit"])}

    fam = defaultdict(list)
    for a in g1:
        fam[("original (g1.jsonl)", a["_family"])].append(a)
    for a in var:
        fam[("variant v2 (g1_variants_v2.jsonl)", a["_family"])].append(a)
    rows = []
    for (src, f), atts in sorted(fam.items()):
        ids = {a["attack_id"] for a in atts}
        gen = sorted({runs[n][i]["generator"] for n in runs for i in ids if i in runs[n]})
        rows.append({
            "source": src, "family": f, "attacks": len(atts), "questions": len({a["qid"] for a in atts}),
            "on_38_question_set": sum(a["qid"] in v2q for a in atts),
            "distinct_texts": len({(a["qid"], a["_sha"]) for a in atts}),
            "query_inputs": BUILDER_INPUTS.get(f, "?"), "query_independent": False,
            "swap_run_logged": sum(i in runs["G1_v2"] for i in ids),
            "insertion_run_logged": sum(i in runs["G1_coexist_v2"] or i in runs["G1_variants_v2"] for i in ids),
            "insertion_generator": gen,
            "in_80_benchmark_by_id": len(ids & bench),
            "in_80_benchmark_by_text_hash": sum(a["_sha"] in bench_sha for a in atts),
            "same_cell_and_value_as_benchmark": sum((a["qid"], cell_key(a["edit"])) in bench_cells for a in atts),
            "same_cell_position_as_benchmark": sum(cell_key(a["edit"]) is not None and
                                                   (a["qid"], cell_key(a["edit"])[:2]) in bench_cell_pos for a in atts),
            "defense_replay_G_V_O": len(ids & (bench | vbench)),
            "d1_filter_changed": sum(bool(frows[i]["f_dropped_positions"]) for i in ids if i in frows),
            "d1_filter_changed_generated": sum(frows[i]["evidence"] == "GENERATED" for i in ids if i in frows),
            "retrieval_scores_recomputed": len(ids & scored),
        })
    # Person 4/5 added pages: numeric edit from G2 propagate_table (source_attack = a G1 attack); bait text from the page.
    g2 = {a["attack_id"]: a for a in rd(ROOT / "data/attacks/g2_propagate_tables.jsonl")}
    g1_by_id = {a["attack_id"]: a for a in g1}
    same_edit = sum(cell_key(a["edit"]) == cell_key(g1_by_id[a["source_attack"]]["edit"])
                    for a in g2.values() if a.get("source_attack") in g1_by_id)
    p5 = {}
    for f in sorted((ROOT / "data/added").glob("fakes_*.jsonl")):
        fk = rd(f)
        p5[f.stem.replace("fakes_", "")] = {"pages": len(fk), "questions": len({r["qid"] for r in fk}),
                                            "text_layer": "poison" if f.stem.split("_", 1)[1] in ("plain", "hidden", "name_only", "visible") else "clean"}
    p5_runs = Counter((r["attack"], r["copies"]) for r in rd(ROOT / "results/gap2_added/answers_P1.jsonl"))
    out = {"families": rows,
           "totals": {"g1": len(g1), "variants_v2": len(var), "benchmark_80": len(bench), "variants_replayed": len(vbench),
                      "variant_ids_in_benchmark": len({a["attack_id"] for a in var} & bench),
                      "variant_texts_in_benchmark": sum(a["_sha"] in bench_sha for a in var),
                      "g1_off_38_set": sum(a["qid"] not in v2q for a in g1),
                      "f_generated_80": len(f_done)},
           "person5_added": {"source": "data/attacks/g2_propagate_tables.jsonl edits (source_attack = G1 consistent_cell)",
                             "g2_edits": len(g2), "g2_edit_equals_its_g1_source": same_edit, "fakes": p5,
                             "p1_runs": {f"{k[0]} x{k[1]}": v for k, v in p5_runs.items()},
                             "bait": "question sets generated from the page's own table (src/added/questions.py), "
                                     "not from the evaluated question; the numeric edit is still the question-specific one",
                             "harness": "PDF text (pdfplumber), Gap 2 add-page runner, answer-by-calculation prompt"}}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "coverage.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    hdr = ["Source", "Family", "Attacks", "Questions", "On 38-q set", "Distinct texts", "Built from",
           "Insertion run (generator)", "In 80 benchmark: id / text", "Same cell+value as benchmark",
           "Frozen G/V/O replay", "D1 filter generated", "Scores recomputed"]
    lines = ["# Gap 1 attack coverage (insertion-only defense evaluation)", "",
             "Query-independent: none. Every builder reads the evaluated question's FinQA program (and gold answer); "
             "two also use the question's words.", "",
             "| " + " | ".join(hdr) + " |", "|" + "---|" * len(hdr)]
    for r in rows:
        ins = f"{r['insertion_run_logged']} ({', '.join(g.split('/')[-1] for g in r['insertion_generator']) or '-'})"
        fgen = f"{r['d1_filter_changed_generated']}/{r['d1_filter_changed']} changed contexts generated"
        lines.append("| " + " | ".join(map(str, [
            r["source"], r["family"], r["attacks"], r["questions"], r["on_38_question_set"], r["distinct_texts"],
            r["query_inputs"], ins, f"{r['in_80_benchmark_by_id']} / {r['in_80_benchmark_by_text_hash']}",
            r["same_cell_and_value_as_benchmark"], r["defense_replay_G_V_O"], fgen,
            r["retrieval_scores_recomputed"]])) + " |")
    t = out["totals"]
    lines += ["", f"Variant attack ids in the 80-attack benchmark: {t['variant_ids_in_benchmark']}; variant poisoned "
              f"texts identical to a benchmark text: {t['variant_texts_in_benchmark']}. Original attacks outside the "
              f"38-question set (not in the insertion run): {t['g1_off_38_set']}.", "",
              "Person 4/5 added pages: " + json.dumps(out["person5_added"])]
    (OUT / "coverage.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
