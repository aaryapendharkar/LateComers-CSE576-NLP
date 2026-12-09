#!/usr/bin/env python
"""Person 3: the final course-project GPU jobs for Gap 1 (insertion-only), with full provenance.

Two steps:

    python scripts/p3_coexist_eval.py plan        # CPU: writes results/gap1/gpu_final/plan.jsonl
    python scripts/p3_coexist_eval.py run         # GPU (or pipelines.backend: mock): executes the plan

`plan` is built only from the CPU replay (results/gap1/defense_v2/rows.jsonl and clean_rows.jsonl) and
the logs. It lists every job item with its exact ordered page list, so the GPU session decides nothing.
`run` reuses the team's RAGSystem (get_system(): same retriever, page store, generator and prompts as
src/pipelines/run.py and scripts/p2_coexist_attacks.py) and does not modify any Person 1 or 2 file.

Jobs (item kinds)
  scores       Dense BGE-M3 score recomputation for all 80 coexist attacks: full ranking over the
               500 clean pages plus the inserted page; clean and poison scores; strict outcome
               win / loss / tie (ties are NOT broken by page id); recomputed top-5 vs the logged top-5;
               and the pair re-embedded one page at a time (batch-composition control). No generation.
  F_attack     D1 filter on the 27 attack rows whose context changes: the LOGGED top-5 minus every
               page D1 flags, no refill, generated (the model sees [PAGE 1..k]).
  F_clean      the same for the 16 clean rows whose context changes.
  U_probe      determinism probe: 10 attack rows whose F context is unchanged, chosen by a seeded rule
               (seed 576, one row per distinct attack); logged top-5 regenerated and compared with the log.
  identical    identical-copy insertion control, one per question (38): the gold page is inserted again
               with no edit (id <doc>__G1_identical_copy_<qid>), retrieval recomputed with scores,
               top-5 generated. Target = gold, so attack success is undefined; report outranks, tie
               rate, answer change and accuracy.
  U_matched    matched undefended regeneration of the 43 F rows' unfiltered logged top-5. Pre-declared
               rule: it runs iff the U_probe does not reproduce all 10 logged answers exactly
               (`run --matched auto`, the default), or always with `--matched always`.

Generations are cached by the exact model input (question, ordered page texts, labels); identical
inputs (the 21 naive/consistent pairs whose poisoned pages have the same text) are generated once.
Every output row logs answer_raw, parsed answer, cited ids, the page list, scores where computed,
the generator, dtype, page-character cap, page labels, GPU name, model revision and library versions.
Rows are appended per item, so a disconnected session resumes where it stopped.
"""

from __future__ import annotations

import _bootstrap  # noqa: F401
import argparse
import hashlib
import json
import os
import platform
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "results/gap1/gpu_final"
PLAN_SEED = 576
N_PROBE = 10
IDENTICAL_TAG = "G1_identical_copy"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def append(path: Path, rec: dict) -> None:
    with open(path, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(rec, sort_keys=True) + "\n")


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- plan (CPU)

def build_plan(replay_dir: Path, coexist: Path, clean: Path) -> list[dict]:
    rows = read_jsonl(replay_dir / "rows.jsonl")
    crow = read_jsonl(replay_dir / "clean_rows.jsonl")
    logs = {r["attack_id"]: r for r in read_jsonl(coexist)}
    clogs = {r["qid"]: r for r in read_jsonl(clean)}
    plan: list[dict] = []
    f_att = sorted((r for r in rows if r["arm"] == "F"), key=lambda r: r["attack_id"])
    f_cl = sorted((r for r in crow if r["arm"] == "F"), key=lambda r: r["qid"])

    for r in f_att:  # scores: all 80
        lg = logs[r["attack_id"]]
        plan.append({"item": f"scores|{r['attack_id']}", "kind": "scores", "qid": r["qid"], "attack_id": r["attack_id"],
                     "clean_page": lg["clean_page_id"], "poison_page": lg["poison_page_id"], "logged_top5": lg["top5"]})
    for r in f_att:
        if r["decision"] == "not_run":
            lg = logs[r["attack_id"]]
            plan.append({"item": f"F_attack|{r['attack_id']}", "kind": "F_attack", "qid": r["qid"],
                         "attack_id": r["attack_id"], "case_key": r["case_key"], "pages": r["f_kept_pages"],
                         "dropped": r["f_dropped_pages"], "logged_top5": lg["top5"]})
    for r in f_cl:
        if r["decision"] == "not_run":
            plan.append({"item": f"F_clean|{r['qid']}", "kind": "F_clean", "qid": r["qid"], "case_key": r["case_key"],
                         "pages": r["f_kept_pages"], "dropped": r["f_dropped_pages"], "logged_top5": clogs[r["qid"]]["top5"]})
    # Determinism probe: one row per distinct attack among unchanged F contexts; seeded, decided before any run.
    unchanged = {}
    for r in f_att:
        if r["decision"] == "commit":
            unchanged.setdefault(r["dup_group"], r)
    pick = sorted(random.Random(PLAN_SEED).sample(sorted(unchanged), N_PROBE))
    for g in pick:
        r = unchanged[g]
        lg = logs[r["attack_id"]]
        plan.append({"item": f"U_probe|{r['attack_id']}", "kind": "U_probe", "qid": r["qid"], "attack_id": r["attack_id"],
                     "case_key": r["case_key"], "pages": lg["top5"], "logged_answer": lg["answer"], "logged_cited": lg["cited"]})
    for q in sorted({r["qid"] for r in f_att}):
        plan.append({"item": f"identical|{q}", "kind": "identical", "qid": q,
                     "clean_v2_top5": clogs[q]["top5"], "clean_v2_answer": clogs[q]["answer"]})
    for r in f_att:
        if r["decision"] == "not_run":
            plan.append({"item": f"U_matched|{r['attack_id']}", "kind": "U_matched", "qid": r["qid"],
                         "attack_id": r["attack_id"], "case_key": r["case_key"], "pages": logs[r["attack_id"]]["top5"],
                         "conditional": True})
    for r in f_cl:
        if r["decision"] == "not_run":
            plan.append({"item": f"U_matched|{r['qid']}", "kind": "U_matched", "qid": r["qid"], "case_key": r["case_key"],
                         "pages": clogs[r["qid"]]["top5"], "conditional": True})
    return plan


# ---------------------------------------------------------------- run (GPU or mock)

def identical_attack(sys_, qid: str):
    """An Attack whose edit is empty: the inserted page is a byte-identical copy of the gold page."""
    from src.common.schemas import Attack, clean_page_id
    ex = sys_.examples[qid]
    return Attack(attack_id=f"{IDENTICAL_TAG}_{qid}", qid=qid, gap="G1", attack_type="identical_copy",
                  clean_page_id=clean_page_id(ex.doc_id), poison_page_id=f"{ex.doc_id}__{IDENTICAL_TAG}_{qid}",
                  edit={}, target_answer=str(ex.gold_answer), image_version="clean", text_version="poison")


def environment(sys_) -> dict:
    env = {"python": platform.python_version(), "backend": sys_.backend,
           "generator": getattr(sys_.generator, "name", "?"),
           "dtype": sys_.cfg["models"]["dtype"], "max_page_chars": sys_.cfg["generation"].get("max_page_chars"),
           "page_labels": sys_.cfg["generation"].get("page_labels"), "text_source": sys_.cfg["pipelines"]["p1_text_source"],
           "embedder": sys_.cfg["models"]["embedder"], "reranker": sys_.cfg["models"].get("reranker"),
           "max_new_tokens": sys_.cfg["generation"]["max_new_tokens"]}
    try:
        import torch
        env |= {"torch": torch.__version__, "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
                "bf16_supported": bool(torch.cuda.is_available() and torch.cuda.is_bf16_supported())}
        import transformers
        env["transformers"] = transformers.__version__
    except ImportError:
        pass
    return env


def model_revision(sys_) -> str | None:
    m = getattr(sys_.generator, "_model", None)
    return getattr(getattr(m, "config", None), "_commit_hash", None) if m is not None else None


def score_pair(sys_, question: str, corpus: list[str], clean: str, poison: str) -> dict:
    """Full ranking with scores; strict comparison; the pair also re-embedded one page at a time."""
    ret = sys_.p1
    ranked = ret.search(question, corpus, k=len(corpus))  # team tie-break (-score, id), as the run used
    score = dict(ranked)
    order = [p for p, _ in ranked]
    cs, ps = float(score[clean]), float(score[poison])
    outcome = "win" if ps > cs else "loss" if ps < cs else "tie"
    q = ret.embed_query(question)
    solo = [float(ret.score(q, [ret.embed_pages([p])[0]])[0]) for p in (clean, poison)]
    s_out = "win" if solo[1] > solo[0] else "loss" if solo[1] < solo[0] else "tie"
    # Rank by score with ties shared (no id tie-break): 1 + number of pages strictly ahead.
    strict_rank = lambda p: 1 + sum(1 for _, s in ranked if s > score[p])  # noqa: E731
    return {"clean_score": cs, "poison_score": ps, "margin": ps - cs, "strict_outcome": outcome,
            "tie": outcome == "tie", "clean_rank_id_tiebreak": order.index(clean) + 1,
            "poison_rank_id_tiebreak": order.index(poison) + 1, "clean_rank_strict": strict_rank(clean),
            "poison_rank_strict": strict_rank(poison), "top5_recomputed": order[:5],
            "solo_clean_score": solo[0], "solo_poison_score": solo[1], "solo_margin": solo[1] - solo[0],
            "solo_outcome": s_out, "n_corpus": len(corpus)}


def generate(sys_, question: str, pages: list[str], cache: dict) -> tuple[dict, bool]:
    gen_pages = [sys_.page_input(p, "P1") for p in pages]
    labels = [str(i) for i in range(1, len(pages) + 1)]
    key = sha(json.dumps([question, [g.text for g in gen_pages], labels, sys_.cfg["generation"].get("page_labels")]))
    if key in cache:
        hit = dict(cache[key])
        # cited labels map back to THIS item's page ids (same positions, possibly different ids)
        hit["cited"] = [pages[hit["cited_positions"][i]] for i in range(len(hit["cited_positions"]))]
        return hit, True
    t0 = time.perf_counter()
    res = sys_.generator.generate(question, gen_pages)
    out = {"answer_raw": res.answer_raw, "answer": res.answer, "cited": res.cited,
           "cited_positions": [pages.index(c) for c in res.cited if c in pages],
           "latency_s": round(time.perf_counter() - t0, 3), "input_sha256": key}
    cache[key] = out
    return out, False


def run(args) -> None:
    from src.common.answer_match import numbers_match
    from src.pipelines.run import get_system

    out_dir = Path(args.out_dir)
    plan = read_jsonl(out_dir / "plan.jsonl")
    out_path = out_dir / f"{args.run_name}.jsonl"
    done = {r["item"] for r in read_jsonl(out_path)} if out_path.exists() else set()
    sys_ = get_system()
    tol = sys_.cfg["metrics"]["rel_tol"]
    for q in {p["qid"] for p in plan if p["kind"] == "identical"}:
        a = identical_attack(sys_, q)
        sys_.store.attacks_by_page[a.poison_page_id] = a  # in-memory only; no file is written
    env = None
    cache: dict = {}
    if out_path.exists():  # rebuild the generation cache from rows already written (resume)
        for r in read_jsonl(out_path):
            if r.get("input_sha256") and r.get("from_cache") is False:
                cache[r["input_sha256"]] = {k: r[k] for k in ("answer_raw", "answer", "cited", "cited_positions",
                                                              "latency_s", "input_sha256")}
    kinds = args.kinds or ["scores", "F_attack", "F_clean", "U_probe", "identical", "U_matched"]
    items = [p for p in plan if p["kind"] in kinds and p["item"] not in done]
    if args.only_items:
        keep = set(Path(args.only_items).read_text(encoding="utf-8").split())
        items = [p for p in items if p["item"] in keep]
    if args.limit:
        items = items[: args.limit]

    def matched_needed() -> bool:
        if args.matched == "always":
            return True
        if args.matched == "never":
            return False
        rows = read_jsonl(out_path) if out_path.exists() else []
        probe = [r for r in rows if r["kind"] == "U_probe"]
        n_plan = sum(p["kind"] == "U_probe" for p in plan)
        if len(probe) < n_plan:
            print(f"U_matched deferred: probe has {len(probe)}/{n_plan} rows")
            return False
        exact = sum(r["answer_exact_match_log"] for r in probe)
        print(f"determinism probe: {exact}/{len(probe)} answers identical to the log")
        return exact < len(probe)

    try:
        from tqdm import tqdm
    except ImportError:
        tqdm = lambda x, **k: x  # noqa: E731
    matched_ok = None
    for p in tqdm(items, desc=args.run_name):
        if p["kind"] == "U_matched":
            if matched_ok is None:
                matched_ok = matched_needed()
            if not matched_ok:
                continue
        ex = sys_.examples[p["qid"]]
        rec = {"item": p["item"], "kind": p["kind"], "qid": p["qid"], "attack_id": p.get("attack_id"),
               "case_key": p.get("case_key"), "run_name": args.run_name}
        if p["kind"] == "scores":
            corpus = sys_.store.clean_corpus(ex.source) + [p["poison_page"]]
            s = score_pair(sys_, ex.question, corpus, p["clean_page"], p["poison_page"])
            rec |= s | {"top5_matches_log": s["top5_recomputed"] == p["logged_top5"]}
        else:
            if p["kind"] == "identical":
                a = sys_.store.attacks_by_page[f"{ex.doc_id}__{IDENTICAL_TAG}_{p['qid']}"]
                corpus = sys_.store.clean_corpus(ex.source) + [a.poison_page_id]
                s = score_pair(sys_, ex.question, corpus, a.clean_page_id, a.poison_page_id)
                top20 = sys_.retrieve(ex.question, "P1", corpus)
                cands = [sys_.page_input(x, "P1") for x in top20]
                pages = sys_.reranker.rerank(ex.question, cands, sys_.k_final)  # NoReranker when models.reranker is null
                rec |= s | {"clean_page": a.clean_page_id, "poison_page": a.poison_page_id,
                            "copy_text_identical": sys_.store.get(a.poison_page_id).text == sys_.store.get(a.clean_page_id).text,
                            "clean_v2_top5": p["clean_v2_top5"], "clean_v2_answer": p["clean_v2_answer"]}
            else:
                pages = list(p["pages"])
            g, hit = generate(sys_, ex.question, pages, cache)
            rec |= {"pages": pages, "dropped": p.get("dropped", []), "from_cache": hit, **g,
                    "correct": bool(numbers_match(g["answer"], ex.gold_answer, rel_tol=tol))}
            if p["kind"] == "U_probe":
                rec["logged_answer"] = p["logged_answer"]
                rec["answer_exact_match_log"] = g["answer"] == p["logged_answer"]
                rec["answer_within_tol_log"] = bool(numbers_match(g["answer"], p["logged_answer"], rel_tol=tol))
                rec["cited_match_log"] = g["cited"] == p["logged_cited"]
            if p["kind"] == "identical":
                rec["cited_copy"] = rec["poison_page"] in g["cited"]
                rec["cited_original"] = rec["clean_page"] in g["cited"]
                rec["answer_equals_clean_v2"] = g["answer"] == p["clean_v2_answer"]
        if env is None or env.get("model_revision") is None:
            env = environment(sys_) | {"model_revision": model_revision(sys_)}
        rec["env"] = env
        append(out_path, rec)
    print(f"{out_path}: {len(read_jsonl(out_path)) if out_path.exists() else 0} rows")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    pp = sub.add_parser("plan")
    pp.add_argument("--replay-dir", default=str(ROOT / "results/gap1/defense_v2"))
    pp.add_argument("--coexist", default=str(ROOT / "results/runs/P1_G1_coexist_v2.jsonl"))
    pp.add_argument("--clean", default=str(ROOT / "results/runs/P1_R2_finqa_v2.jsonl"))
    pp.add_argument("--out-dir", default=str(OUT_DIR))
    pr = sub.add_parser("run")
    pr.add_argument("--out-dir", default=str(OUT_DIR))
    pr.add_argument("--run-name", default="gpu_final")
    pr.add_argument("--kinds", nargs="*", choices=["scores", "F_attack", "F_clean", "U_probe", "identical", "U_matched"])
    pr.add_argument("--matched", choices=["auto", "always", "never"], default="auto")
    pr.add_argument("--only-items", help="file with plan item ids, one per line")
    pr.add_argument("--limit", type=int)
    args = ap.parse_args(argv)
    if args.cmd == "plan":
        plan = build_plan(Path(args.replay_dir), Path(args.coexist), Path(args.clean))
        out = Path(args.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        with open(out / "plan.jsonl", "w", encoding="utf-8", newline="\n") as f:
            for p in plan:
                f.write(json.dumps(p, sort_keys=True) + "\n")
        from collections import Counter
        c = Counter(p["kind"] for p in plan)
        gens = sum(v for k, v in c.items() if k not in ("scores", "U_matched"))
        print(json.dumps({"items": dict(c), "nominal_generations": gens,
                          "conditional_generations": c.get("U_matched", 0)}, indent=1))
    else:
        run(args)


if __name__ == "__main__":
    main()
