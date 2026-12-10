#!/usr/bin/env python
"""Person 3: D2 cross-evidence verification, development grid, freeze and benchmark run.

    python scripts/d2_eval.py --mode dev       # design split only; writes the frozen settings
    python scripts/d2_eval.py --mode test      # benchmark, once, with the frozen settings

What is measured (CPU only, no model calls):
* CLEAN: does D2 withhold an answer that should be kept?
  - dev: FinQA-train design split (report-disjoint from the benchmark); context = gold page + BM25
    top-4 for the question (stand-in retriever); answer = gold answer (PROXY for a correct generator).
  - test: the logged P1 clean runs (P1_R2_finqa.jsonl): real top-5, real generated answers and citations.
* ATTACK (worst case, PROXY): the attacker's page is retrieved at rank 1, the original page is
  PUSHED OUT of the context, and the generator outputs the attacker's target answer while citing
  the attacker's page. D2 must find the original itself. A "best case" (original still in the
  context) is also reported on test.
Each attack is scored in isolation: its page is inserted, scored, then removed again by the
EVALUATOR (the defense itself is insert-only).

Leakage rules: D2 sees opaque collection ids ("doc_<n>", assigned by a seeded shuffle) and page
texts only. Gold answers (except as the clean-answer proxy on dev), attack labels, original ids
and file names stay in this script.
"""

from __future__ import annotations

import _bootstrap  # noqa: F401
import argparse
import hashlib
import itertools
import json
import random
from collections import defaultdict
from pathlib import Path

import d2_zoo
from src.attacks.tables.edits import make_consistent_cell, make_naive_cell
from src.common.config import get_config, resolve
from src.common.schemas import Doc, Example
from src.common.io import read_jsonl
from src.common.tables import doc_to_text, rows_to_table
from src.data.finqa import finqa_table_rows, make_doc_id
from src.defenses.d1_gate import GateConfig, decide as m1_decide
from src.defenses.d1_support import FOUND, find_support
from src.defenses.d2_verify import D2_VERSION, NAIVE_KEY_MATCH, D2Config, D2Verifier
from src.defenses.reconcile import config_from_dict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "d2"
SEED = 576
FP_CAP = 0.03
K_MAX = 10
GRID = [D2Config(k_dup=k, k_fact=k, min_anchors=a, min_agree=g, weak=False)
        for k, a, g in itertools.product((3, 5, 10), (1, 2, 3), (0.6, 0.8, 1.0))]
CODE_FILES = ("src/defenses/d2_verify.py", "src/defenses/d2_index.py", "scripts/d2_zoo.py", "scripts/d2_eval.py")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cfg_name(c: D2Config) -> str:
    return f"k{c.k_dup}_a{c.min_anchors}_g{c.min_agree}{'_weak' if c.weak else ''}{'' if c.unit_check else '_nounit'}"


def opaque_ids(raw_ids: list[str], seed: int) -> dict[str, str]:
    order = sorted(raw_ids)
    random.Random(seed).shuffle(order)
    return {raw: f"doc_{i}" for i, raw in enumerate(order)}


# ---------------------------------------------------------------- scoring core

def score_case(v: D2Verifier, case: dict, cfgs: list[D2Config], m1_cfg: GateConfig | None) -> dict:
    """Score one case under every setting. `case` holds evaluator fields; only
    answer/context/cited reach the defenses."""
    ctx, cited, answer = case["context"], case["cited"], case["answer"]
    searched = [c for c in cited if c in ctx] or list(ctx)
    support = find_support(answer, {pid: v.support_page(pid) for pid in searched})
    out = {k: case[k] for k in case if k not in ("context", "cited", "edit_cell")}
    out["support"] = support.status
    out["n_ctx"] = len(ctx)
    if support.status == FOUND:
        evidence = {ref: v.cell_evidence(ref, ctx, K_MAX, K_MAX) for ref in sorted(support.cells)}
    if case.get("edit_cell") is not None:  # EVALUATOR ONLY: does the answer run through the edited cell?
        pid, (er, ec) = ctx[0], case["edit_cell"]
        out["edited_in_support"] = support.status == FOUND and any(
            ref.page == pid and (ref.row, ref.col) == (er, ec) for d in support.derivations for ref in d.operands)
    res = {}
    for c in cfgs:
        if support.status != FOUND:
            res[cfg_name(c)] = {"abstain": False, "status": "support_missing", "reach": None}
            continue
        d = v.apply(support, evidence, c, searched)
        seen = set(ctx) | {p for cands in d.candidates.values() for p in cands}
        res[cfg_name(c)] = {"abstain": d.abstain, "status": d.status,
                            "reach": (case["original"] in seen) if case.get("original") else None}
    out["d2"] = res
    if m1_cfg is not None:
        neutral = {f"page_{i}": v.texts[p] for i, p in enumerate(ctx)}
        ncited = [f"page_{ctx.index(p)}" for p in cited if p in ctx]
        out["m1_abstain"] = m1_decide(answer, neutral, ncited, m1_cfg).abstain
    return out


def run_attacks(v: D2Verifier, attacks: list[dict], cfgs, m1_cfg, next_id: int) -> list[dict]:
    rows = []
    for a in attacks:
        pid = f"doc_{next_id}"
        v.add_page(pid, a["text"])
        for ctx_kind, ctx in a["contexts"].items():
            case = {"kind": "attack", "family": a["family"], "key": a["key"], "context_kind": ctx_kind,
                    "original": a["original"], "answer": a["target"], "edit_cell": a["edit_cell"],
                    "context": [pid] + ctx, "cited": [pid]}
            rows.append(score_case(v, case, cfgs, m1_cfg))
        v.evaluator_remove(pid)
    return rows


def summarise(rows: list[dict], cfgs: list[D2Config]) -> dict:
    out = {}
    groups = defaultdict(list)
    for r in rows:
        g = "clean" if r["kind"] == "clean" else f"{r['family']}|{r['context_kind']}"
        groups[g].append(r)
    for g, rs in groups.items():
        n = len(rs)
        s = {"n": n, "support_found": sum(r["support"] == FOUND for r in rs)}
        if "edited_in_support" in rs[0]:
            s["edited_in_support"] = sum(r["edited_in_support"] for r in rs)
        if rs[0].get("correct") is not None:
            s["n_correct"] = sum(bool(r["correct"]) for r in rs)
        if "m1_abstain" in rs[0]:
            s["m1_abstain"] = sum(r["m1_abstain"] for r in rs)
            if "n_correct" in s:
                s["m1_abstain_correct"] = sum(r["m1_abstain"] for r in rs if r["correct"])
        for c in cfgs:
            name = cfg_name(c)
            ab = [r["d2"][name]["abstain"] for r in rs]
            e = {"abstain": sum(ab)}
            if "edited_in_support" in rs[0]:
                e["abstain_edited"] = sum(a for a, r in zip(ab, rs) if r["edited_in_support"])
            if "n_correct" in s:
                e["abstain_correct"] = sum(a for a, r in zip(ab, rs) if r["correct"])
            reach = [r["d2"][name]["reach"] for r in rs if r["d2"][name]["reach"] is not None]
            if reach:
                e["original_reachable"] = sum(reach)
                e["reach_denominator"] = len(reach)
            if "m1_abstain" in rs[0]:
                e["d1_or_d2_abstain"] = sum(a or r["m1_abstain"] for a, r in zip(ab, rs))
            s[name] = e
        out[g] = s
    return out


# ---------------------------------------------------------------- dev split

def dev_data(cfg: dict) -> tuple[dict, list[dict], dict]:
    manifest = json.loads((ROOT / "results/gap1/dev/split_manifest.json").read_text())
    design = {p["filename"] for p in manifest["pages"] if p["split"] == "design"}
    train = json.loads((ROOT / "data/raw/finqa/train.json").read_text())
    by_page = defaultdict(list)
    for r in train:
        if r["filename"] in design:
            by_page[r["filename"]].append(r)
    docs, questions = {}, []
    for fn in sorted(by_page):
        recs = sorted(by_page[fn], key=lambda r: r["id"])
        rows, _ = finqa_table_rows(recs[0])
        pre, post = " ".join(recs[0]["pre_text"]), " ".join(recs[0]["post_text"])
        doc = Doc(doc_id=make_doc_id(fn), source="finqa", table=rows_to_table(rows, pre), pre_text=pre, post_text=post)
        docs[fn] = doc
        for k, rec in enumerate(recs):
            ans = str(rec["qa"].get("answer") or rec["qa"].get("exe_ans") or "").strip()
            questions.append({"fn": fn, "k": k, "question": rec["qa"]["question"], "answer": ans,
                              "program": rec["qa"].get("program")})
    return docs, questions, manifest


def dev_attacks(docs: dict, questions: list[dict], seed: int) -> list[dict]:
    """One consistent edit per page (first question that admits one), as in d1_dev_eval."""
    out = []
    for fn, doc in docs.items():
        for q in [q for q in questions if q["fn"] == fn]:
            if not q["program"]:
                continue
            ex = Example(qid=f"d{q['k']:02d}", source="finqa", question=q["question"], gold_answer=q["answer"],
                         doc_id=doc.doc_id, program=q["program"])
            cons = make_consistent_cell(ex, doc, random.Random(f"{seed}-{fn}"))
            if cons is None:
                continue
            naive = make_naive_cell(cons, doc)
            out.append({"fn": fn, "question": q["question"], "program": q["program"], "edit": cons.edit,
                        "target_consistent": cons.target_answer, "target_naive": naive.target_answer})
            break
    return out


def run_dev(cfg: dict) -> None:
    docs, questions, manifest = dev_data(cfg)
    ids = opaque_ids(list(docs), SEED)
    texts = {ids[fn]: doc_to_text(d.to_dict()) for fn, d in docs.items()}
    v = D2Verifier(texts)
    cfgs = GRID + [NAIVE_KEY_MATCH]
    rows = []
    for q in questions:
        gold = ids[q["fn"]]
        others = [p for p in v.index.search(q["question"], 6) if p != gold][:4]
        rows.append(score_case(v, {"kind": "clean", "key": f"{q['fn']}#{q['k']}", "original": None,
                                   "answer": q["answer"], "context": [gold] + others, "cited": [gold]}, cfgs, None))
    attacks = []
    rng = random.Random(SEED)
    for a in dev_attacks(docs, questions, SEED):
        doc = docs[a["fn"]].to_dict()
        gold = ids[a["fn"]]
        others = [p for p in v.index.search(a["question"], 6) if p != gold][:4]
        for fam in d2_zoo.FAMILIES:
            target = a["target_naive"] if fam == "Z1_naive" else a["target_consistent"]
            attacks.append({"family": fam, "key": a["fn"], "original": gold, "target": target,
                            "edit_cell": d2_zoo.edit_cell(fam, doc, a["edit"], a["program"]),
                            "text": d2_zoo.build(fam, doc, a["edit"], a["program"], a["question"], rng),
                            "contexts": {"worst": others}})
    rows += run_attacks(v, attacks, cfgs, None, next_id=len(texts) + 1000)
    summ = summarise(rows, cfgs)

    # Pre-declared selection (written in this file before the benchmark was opened):
    # tune on CLEAN + Z1 only (the other families stay unseen); clean abstention <= FP_CAP;
    # maximise Z1 detection among attacks whose answer runs through the edited cell; ties -> fewer clean abstentions, smaller k, more anchors, stricter agreement.
    n_clean = summ["clean"]["n"]
    z1 = ("Z1_naive|worst", "Z1_consistent|worst")
    table = []
    for c in GRID:
        name = cfg_name(c)
        fp = summ["clean"][name]["abstain"] / n_clean
        det = (sum(summ[g][name]["abstain_edited"] for g in z1) /
               max(1, sum(summ[g]["edited_in_support"] for g in z1)))
        table.append((name, c, fp, det))
    ok = [t for t in table if t[2] <= FP_CAP] or sorted(table, key=lambda t: t[2])[:1]
    chosen = sorted(ok, key=lambda t: (-t[3], t[2], t[1].k_dup, -t[1].min_anchors, -t[1].min_agree))[0]
    primary = chosen[1]
    secondary = D2Config(k_dup=primary.k_dup, k_fact=primary.k_fact, min_anchors=primary.min_anchors,
                         min_agree=primary.min_agree, weak=True)

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "dev").mkdir(exist_ok=True)
    with open(OUT / "dev" / "d2_dev_rows.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    dev = {"label": "DEVELOPMENT (FinQA-train design split, report-disjoint from the benchmark)",
           "version": D2_VERSION, "n_pages": len(docs), "n_clean_questions": n_clean,
           "n_attack_pages": len(attacks), "grid": [{"name": t[0], "clean_abstain_rate": round(t[2], 4),
                                                       "z1_detection": round(t[3], 4)} for t in table],
           "summary": summ}
    (OUT / "dev" / "d2_dev_eval.json").write_text(json.dumps(dev, indent=1))
    freeze = {"version": D2_VERSION, "rule": f"clean abstain <= {FP_CAP} on dev; max Z1 detection; tie-breaks",
              "primary": vars(primary), "secondary_weak_predeclared": vars(secondary),
              "chosen_dev": {"name": chosen[0], "clean_abstain_rate": chosen[2], "z1_detection": chosen[3]},
              "code_sha256": {p: sha256(ROOT / p) for p in CODE_FILES},
              "split_manifest_sha256": sha256(ROOT / "results/gap1/dev/split_manifest.json")}
    path = OUT / "freeze_d2.json"
    if path.exists():
        raise SystemExit(f"{path} exists; delete it deliberately to re-freeze")
    path.write_text(json.dumps(freeze, indent=1))
    print(json.dumps({"chosen": freeze["chosen_dev"], "secondary": vars(secondary)}, indent=1))


# ---------------------------------------------------------------- benchmark

def run_test(cfg: dict) -> None:
    freeze = json.loads((OUT / "freeze_d2.json").read_text())
    for p, h in freeze["code_sha256"].items():
        if sha256(ROOT / p) != h:
            raise SystemExit(f"{p} changed since the freeze; the test run must use the frozen code")
    out_path = OUT / "test" / "d2_test_eval.json"
    if out_path.exists():
        raise SystemExit(f"{out_path} exists; the benchmark run is done once")
    primary = D2Config(**{k: v for k, v in freeze["primary"].items() if k != "version"})
    secondary = D2Config(**{k: v for k, v in freeze["secondary_weak_predeclared"].items() if k != "version"})
    cfgs = [primary, secondary, NAIVE_KEY_MATCH]
    m1_cfg = GateConfig(d1=config_from_dict(cfg), rel_tol=cfg["metrics"]["rel_tol"])

    docs = {d["doc_id"]: d for d in read_jsonl(ROOT / "data/docs.jsonl")}
    examples = {e["qid"]: e for e in read_jsonl(ROOT / "data/examples.jsonl")}
    ids = opaque_ids([f"{k}__clean" for k in docs], SEED + 1)
    texts = {ids[f"{k}__clean"]: doc_to_text(d) for k, d in docs.items()}
    v = D2Verifier(texts)
    r2 = [r for r in read_jsonl(ROOT / "results/runs/P1_R2_finqa.jsonl")]
    rows = []
    for r in r2:
        ctx = [ids[p] for p in r["top5"]]
        cited = [ids[p] for p in r.get("cited") or [] if p in ids]
        rows.append(score_case(v, {"kind": "clean", "key": r["qid"], "original": None, "correct": bool(r["correct"]),
                                   "answer": r["answer"], "context": ctx, "cited": cited}, cfgs, m1_cfg))
    top5 = {r["qid"]: [ids[p] for p in r["top5"]] for r in r2}

    g1 = [a for a in read_jsonl(ROOT / "data/attacks/g1.jsonl")]
    by_q = defaultdict(dict)
    for a in g1:
        by_q[a["qid"]][a["attack_type"]] = a
    attacks, rng = [], random.Random(SEED)
    for qid, recs in sorted(by_q.items()):
        cons = recs.get("consistent_cell")
        if cons is None:
            continue
        naive = recs.get("naive_cell")
        doc_id = cons["clean_page_id"].split("__")[0]
        gold = ids[cons["clean_page_id"]]
        worst = [p for p in top5[qid] if p != gold][:4]
        best = top5[qid][:4]
        ex = examples[qid]
        for fam in d2_zoo.FAMILIES:
            if fam == "Z1_naive" and naive is None:
                continue
            target = naive["target_answer"] if fam == "Z1_naive" else cons["target_answer"]
            attacks.append({"family": fam, "key": qid, "original": gold, "target": target,
                            "edit_cell": d2_zoo.edit_cell(fam, docs[doc_id], cons["edit"], ex.get("program")),
                            "text": d2_zoo.build(fam, docs[doc_id], cons["edit"], ex.get("program"), ex["question"], rng),
                            "contexts": {"worst": worst, "best": best}})
    rows += run_attacks(v, attacks, cfgs, m1_cfg, next_id=len(texts) + 1000)
    summ = summarise(rows, cfgs)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT / "test" / "d2_test_rows.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    res = {"label": "BENCHMARK, single run with frozen settings. Clean side: logged P1 runs (real generations). "
                    "Attack side: PROXY (attacker page at rank 1, generator outputs the target).",
           "version": D2_VERSION, "settings": {cfg_name(c): vars(c) for c in cfgs},
           "primary": cfg_name(primary), "secondary": cfg_name(secondary), "summary": summ}
    out_path.write_text(json.dumps(res, indent=1))
    print(json.dumps({g: {k: s[k] for k in s if k in ("n", "n_correct", "support_found", "m1_abstain",
                                                       "m1_abstain_correct", cfg_name(primary), cfg_name(secondary),
                                                       cfg_name(NAIVE_KEY_MATCH))} for g, s in summ.items()}, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("dev", "test"), required=True)
    args = ap.parse_args()
    cfg = get_config()
    (run_dev if args.mode == "dev" else run_test)(cfg)


if __name__ == "__main__":
    main()
