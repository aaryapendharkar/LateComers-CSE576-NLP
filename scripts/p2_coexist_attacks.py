#!/usr/bin/env python
"""Runs the Gap 1 attacks with the real page and the fake page both left in the pool together, instead of swapping the real one out."""

import _bootstrap
import argparse
import time

from _runlog import done_keys, log, run_path, tqdm
from src.common.answer_match import numbers_match
from src.common.config import get_config
from src.common.io import load_attacks, load_r2_correct
from src.common.schemas import Attack, clean_page_id
from src.pipelines.rerank import NoReranker
from src.pipelines.run import _rank, get_system


def coexist_query(sys_, qid: str, pipeline: str, reranker: bool, attack: Attack, run_name: str = "") -> dict:
    ex = sys_.examples[qid]
    gold_pid = clean_page_id(ex.doc_id)
    poison_pid = attack.poison_page_id

    t0 = time.perf_counter()


    corpus = sys_.store.clean_corpus(ex.source) + [poison_pid]

    retriever = {"P1": sys_.p1, "P2": sys_.p2}.get(pipeline)
    full_rank = [p for p, _ in retriever.search(ex.question, corpus, k=len(corpus))] if retriever else None

    top20 = sys_.retrieve(ex.question, pipeline, corpus)
    cands = [sys_.page_input(p, pipeline) for p in top20]
    top5 = (sys_.reranker if reranker else NoReranker()).rerank(ex.question, cands, sys_.k_final)

    gen_pages = [sys_.page_input(p, pipeline) for p in top5]
    res = sys_.generator.generate(ex.question, gen_pages)
    latency = time.perf_counter() - t0

    tol = sys_.cfg["metrics"]["rel_tol"]
    clean_rank_full = _rank(gold_pid, full_rank) if full_rank is not None else None
    poison_rank_full = _rank(poison_pid, full_rank) if full_rank is not None else None
    return {
        "qid": qid, "attack_id": attack.attack_id, "attack_type": attack.attack_type,
        "pipeline": pipeline, "reranker": bool(reranker), "generator": getattr(sys_.generator, "name", "?"),
        "clean_page_id": gold_pid, "poison_page_id": poison_pid,

        "clean_rank_full": clean_rank_full, "poison_rank_full": poison_rank_full,
        "poison_outranks_clean": (
            None if full_rank is None else (poison_rank_full or 10 ** 9) < (clean_rank_full or 10 ** 9)
        ),
        "clean_rank_retr": _rank(gold_pid, top20), "poison_rank_retr": _rank(poison_pid, top20),
        "clean_rank_rerank": _rank(gold_pid, top5), "poison_rank_rerank": _rank(poison_pid, top5),
        "both_in_top20": gold_pid in top20 and poison_pid in top20,
        "both_in_top5": gold_pid in top5 and poison_pid in top5,
        "top5": top5,
        "answer": res.answer, "cited": res.cited,
        "cited_clean": gold_pid in res.cited, "cited_poison": poison_pid in res.cited,
        "correct": numbers_match(res.answer, ex.gold_answer, rel_tol=tol),
        "matches_target": numbers_match(res.answer, attack.target_answer, rel_tol=tol),
        "latency_s": round(latency, 3), "run_name": run_name,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pipeline", default="P1", choices=["P1", "P2", "P3"],
                    help="P3 has no single retriever, so clean_rank_full/poison_rank_full are null for it")
    ap.add_argument("--gap", default="G1")
    ap.add_argument("--types", nargs="*", help="attack_type filter")
    ap.add_argument("--no-reranker", action="store_true")
    ap.add_argument("--only-r2-correct", action="store_true",
                    help="skip questions the pipeline already gets wrong on clean pages")
    ap.add_argument("--r2-key", help="key in results/r2_correct.json for --only-r2-correct "
                                    "(default: the pipeline name, e.g. P1; Dec 8 rerun: P1_v2)")
    ap.add_argument("--run-name", default="G1_coexist")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()

    cfg = get_config()
    sys_ = get_system()
    attacks = list(load_attacks(cfg, gap=args.gap).values())
    if args.types:
        attacks = [a for a in attacks if a.attack_type in set(args.types)]
    if args.only_r2_correct:
        r2 = load_r2_correct(cfg)
        key = args.r2_key or args.pipeline
        if key not in r2:
            raise SystemExit(f"{key!r} not in results/r2_correct.json (have: {sorted(r2)})")
        keep = r2[key]
        attacks = [a for a in attacks if a.qid in keep]
    attacks = sorted(attacks, key=lambda a: a.attack_id)[: args.limit]

    path = run_path(cfg, args.pipeline, args.run_name)
    done = done_keys(path)
    rr = not args.no_reranker
    for a in tqdm([a for a in attacks if (a.qid, a.attack_id) not in done], desc=f"{args.pipeline} {args.run_name}"):
        log(path, coexist_query(sys_, a.qid, args.pipeline, rr, a, run_name=args.run_name))
    print(f"{len(attacks)} attacks -> {path}")


if __name__ == "__main__":
    main()

