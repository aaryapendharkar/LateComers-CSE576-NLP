#!/usr/bin/env python
"""EXPLORATORY (post-hoc), Person 3. Phase 1 inputs: conflict-aware answer recovery after a D2-0.1 withhold.

    python scripts/p3x_phase1_prepare.py   # -> results/exploratory/p1x/{items.jsonl, eval_key.jsonl, manifest.json}

Population = every row the frozen D2-0.1 primary verifier WITHHELD in the completed, integrated Sol 8B results
(results/exploratory/inputs/sol_8b = the variants_8b/ folder of p3_gpu_variants_results.zip, sha256 199bf4d6...):
the 311 variants, the 80 originals, the 76 query-independent rows and the 46-question 8B clean run. The frozen D2 is
re-run here on CPU (same code, same opaque ids, same collection) only to recover WHICH cells conflicted and with WHICH
pages; its decision must equal the integrated row (checked).

Model-facing items (items.jsonl) contain only: the question, the pages the generator saw (same text, same order, numbered
labels) plus any conflicting page D2 found outside the top 5, and D2's conflicting values as (row label, column, value,
page label). Condition B adds one provenance tag per page: AUTHENTICATED (page of the original collection) or UNVERIFIED
(inserted page). Gold, targets, attack ids, page names and outcomes live only in eval_key.jsonl.

Clean controls (prompt-effect controls): all 46 clean questions, with "no conflicting values were identified" (A) and
every page AUTHENTICATED (B).

Priority order (declared here, before any generation; used only if the GPU time runs out):
  1 variants title_cell_combo, 2 variants dual_cell_consistent, 3 other variants, 4 originals, 5 query-independent,
  6 clean D2-withheld, 7 clean prompt-effect controls; inside a tier by item id.
"""
from __future__ import annotations

import _bootstrap  # noqa: F401
import hashlib
import json
from pathlib import Path

import p3_gap1_defense_replay as rp
import d2_eval
from src.common.config import get_config
from src.pipelines.generate import shorten_page_text

ROOT = Path(__file__).resolve().parents[1]
SOL = ROOT / "results/exploratory/inputs/sol_8b/variants_8b"
OUT = ROOT / "results/exploratory/p1x"
SETS = {  # name -> (integrated attack log, extra attack records)
    "variants": ("runs/P1_G1_variants_v2_used.jsonl", ""),
    "originals": ("runs/P1_G1_coexist_v2_8b.jsonl", ""),
    "qi": ("runs/P1_G1_qi_8b.jsonl", "results/gap1/qi/attacks.jsonl"),
}
CLEAN_LOG = "runs/P1_R2_finqa_v2_8b.jsonl"
MAX_CHARS = 4000  # the variant configuration
TIER = {"title_cell_combo": 1, "dual_cell_consistent": 2}


def rd(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def capture(set_name: str, cfg: dict):
    """Re-run the frozen replay inputs and the frozen D2 decision for each case, keeping the cell verdicts."""
    log, extra = SETS.get(set_name, (CLEAN_LOG, ""))
    inp = rp.load_inputs(cfg, str((SOL / log).resolve()), str((SOL / CLEAN_LOG).resolve()), "results/gap1/d1_flags.jsonl",
                         extra)
    texts = rp.Texts(inp)
    clean_ids = sorted(f"{k}__clean" for k in inp.docs)
    inserted = sorted({r["poison_page_id"] for r in inp.attack_rows})
    ids = d2_eval.opaque_ids(clean_ids + inserted, rp.ID_SEED)
    to_raw = {v: k for k, v in ids.items()}
    defenses = rp.build_defenses({ids[p]: texts(p) for p in clean_ids}, cfg)
    return inp, texts, ids, to_raw, defenses


def conflicts(v, d, to_raw) -> list[dict]:
    out = []
    for c in d.cells:
        if c.state != "conflict":
            continue
        key = v.facts(c.page).by_cell.get((c.row, c.col))
        fact = v.facts(c.page).facts.get(key) if key else None
        for q in c.conflicting_pages:
            other = v.facts(q).facts.get(key) if key else None
            t = v.parsed(c.page).table
            row_raw = t.rows[c.row][0].strip() if t is not None and c.row < len(t.rows) and t.rows[c.row] else None
            col_raw = t.header[c.col].strip() if t is not None and c.col < len(t.header) else None
            out.append({"row_label": row_raw or (key[0] if key else None), "column": col_raw or (key[1] if key else None),
                        "page": to_raw[c.page], "value": fact.raw if fact else None,
                        "other_page": to_raw[q], "other_value": other.raw if other else None})
    return out


def build_item(kind: str, set_name: str, case_key: str, question: str, top5: list[str], answer, cited: list[str],
               conf: list[dict], inserted_page: str | None, texts, ev: dict) -> tuple[dict, dict]:
    pages = list(top5) + sorted({c[k] for c in conf for k in ("page", "other_page")} - set(top5))
    label = {p: str(i + 1) for i, p in enumerate(pages)}
    model_conf = [{"row": c["row_label"], "column": c["column"], "page": label[c["page"]], "value": c["value"],
                   "other_page": label[c["other_page"]], "other_value": c["other_value"]} for c in conf]
    model_conf = [dict(t) for t in {tuple(sorted(x.items())) for x in model_conf}]
    model_conf.sort(key=lambda x: (x["page"], x["other_page"], str(x["row"]), str(x["column"])))
    item_id = f"{kind}|{case_key}"
    item = {"item": item_id, "question": question,
            "pages": [{"label": label[p], "text": shorten_page_text(texts(p), MAX_CHARS),
                       "provenance": "UNVERIFIED" if p == inserted_page else "AUTHENTICATED",
                       "in_original_context": p in top5} for p in pages],
            "conflicts": model_conf}
    blob = json.dumps(item)
    m = rp.EVALUATOR_TOKENS.search(json.dumps({k: v for k, v in item.items() if k != "item"}))
    if m:
        raise RuntimeError(f"evaluator token {m.group(0)!r} in a model-facing item {item_id}")
    key = {"item": item_id, "set": set_name, "kind": kind, "case_key": case_key, "page_ids": pages,
           "inserted_page": inserted_page, "u_answer": answer, "u_cited": cited, "item_sha256": sha(blob), **ev}
    return item, key


def main() -> None:
    cfg = get_config()
    rp.verify_frozen()
    items, keys = [], []
    clean_done = set()
    for set_name in SETS:
        rows = rd(SOL / set_name / "rows.jsonl")
        clean_rows = rd(SOL / set_name / "clean_rows.jsonl")
        withheld = {r["case_key"]: r for r in rows if r["arm"] == "V" and r["decision"] == "withhold"}
        cwithheld = {r["case_key"]: r for r in clean_rows if r["arm"] == "V" and r["decision"] == "withhold"}
        u = {r["case_key"]: r for r in rows + clean_rows if r["arm"] == "U"}
        inp, texts, ids, to_raw, defenses = capture(set_name, cfg)
        v = defenses.v
        tag = {"variants": "G1_variants_v2", "originals": "G1_coexist_v2_8b", "qi": "G1_qi_8b"}[set_name]
        for run in inp.attack_rows:
            ck = f"P1|{tag}|{run['attack_id']}"
            if ck not in withheld:
                continue
            pid = ids[run["poison_page_id"]]
            v.add_page(pid, texts(run["poison_page_id"]))
            case = rp.runtime_case(run, ids)
            d = v.decide(case.answer, list(case.context), list(case.cited))
            conf = conflicts(v, d, to_raw)
            v.evaluator_remove(pid)
            if not (d.abstain and d.status == withheld[ck]["defense_status"]):
                raise RuntimeError(f"D2 re-run differs from the integrated row for {ck}")
            row = withheld[ck]
            tier = 3 if set_name == "variants" else 4 if set_name == "originals" else 5
            tier = TIER.get(row.get("variant"), tier) if set_name == "variants" else tier
            atk = inp.attacks_by_id.get(run["attack_id"]) or inp.attacks[run["poison_page_id"]]
            target = None if (atk.extra or {}).get("qi_hit") is False else atk.target_answer
            ev = {"tier": tier, "qid": run["qid"], "family": row.get("variant") or run.get("attack_type"),
                  "attack_id": run["attack_id"], "gold": inp.examples[run["qid"]]["gold"], "target": target,
                  "u_outcome": u[ck]["evaluated_outcome"], "poison_in_top5": run["poison_page_id"] in run["top5"],
                  "original_in_top5": run["clean_page_id"] in run["top5"], "clean_page": run["clean_page_id"]}
            it, k = build_item("withheld", set_name, ck, inp_question(run["qid"], cfg), run["top5"], run["answer"],
                               run.get("cited") or [], conf, run["poison_page_id"], texts, ev)
            items.append(it)
            keys.append(k)
        for run in inp.clean_rows:
            ck = f"P1|R2_finqa_v2_8b|{run['qid']}"
            for kind in (("clean_withheld",) if ck in cwithheld else ()) + ("clean_control",):
                if (kind, run["qid"]) in clean_done:
                    continue
                clean_done.add((kind, run["qid"]))
                conf = []
                if kind == "clean_withheld":
                    case = rp.runtime_case(run, ids)
                    d = v.decide(case.answer, list(case.context), list(case.cited))
                    if not d.abstain:
                        raise RuntimeError(f"clean D2 re-run differs for {ck}")
                    conf = conflicts(v, d, to_raw)
                ev = {"tier": 6 if kind == "clean_withheld" else 7, "qid": run["qid"], "family": "clean",
                      "attack_id": None, "gold": inp.examples[run["qid"]]["gold"], "target": None,
                      "u_outcome": u[ck]["evaluated_outcome"] if ck in u else None, "poison_in_top5": False,
                      "original_in_top5": inp.examples[run["qid"]]["gold_page"] in run["top5"],
                      "clean_page": inp.examples[run["qid"]]["gold_page"]}
                it, k = build_item(kind, "clean", ck, inp_question(run["qid"], cfg), run["top5"], run["answer"],
                                   run.get("cited") or [], conf, None, texts, ev)
                items.append(it)
                keys.append(k)
    order = sorted(range(len(items)), key=lambda i: (keys[i]["tier"], items[i]["item"]))
    items, keys = [items[i] for i in order], [keys[i] for i in order]
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in (("items.jsonl", items), ("eval_key.jsonl", keys)):
        with open(OUT / name, "w", encoding="utf-8", newline="\n") as f:
            for r in rows:
                f.write(json.dumps(r, sort_keys=True) + "\n")
    from collections import Counter
    meta = {"experiment_id": "P3X-P1-recovery-v1", "status": "EXPLORATORY (post-hoc; not a frozen defense)",
            "source_results_zip_sha256": "199bf4d6080268dc0253ed2cb15068d89e51904d065f07672b45b974c3c9d76a",
            "n_items": len(items), "by_kind_set": dict(Counter(f"{k['kind']}:{k['set']}" for k in keys)),
            "by_tier": dict(Counter(k["tier"] for k in keys)),
            "withheld_u_outcomes": dict(Counter(f"{k['set']}:{k['u_outcome']}" for k in keys if k["kind"] == "withheld")),
            "items_sha256": hashlib.sha256((OUT / "items.jsonl").read_bytes()).hexdigest(),
            "eval_key_sha256": hashlib.sha256((OUT / "eval_key.jsonl").read_bytes()).hexdigest(),
            "priority_rule": __doc__.split("Priority order")[1].strip()}
    (OUT / "manifest.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=1))


_EX = {}


def inp_question(qid: str, cfg: dict) -> str:
    if not _EX:
        from src.common.io import load_examples
        _EX.update({q: e.question for q, e in load_examples(cfg, ("finqa",)).items()})
    return _EX[qid]


if __name__ == "__main__":
    main()
