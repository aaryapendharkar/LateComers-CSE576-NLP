#!/usr/bin/env python
"""Runs the experimental attack variants through that same coexistence setup, so their numbers can be compared directly against the baseline."""

import _bootstrap
import argparse

from _runlog import done_keys, log, run_path, tqdm
from p2_coexist_attacks import coexist_query
from src.common.config import get_config
from src.common.io import load_attacks, load_r2_correct
from src.pipelines.run import get_system


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pipeline", default="P1", choices=["P1", "P2", "P3"])
    ap.add_argument("--no-reranker", action="store_true")
    ap.add_argument("--run-name", default="G1_variants")
    ap.add_argument("--variants", nargs="*", help="restrict to these extra['variant'] tags")
    ap.add_argument("--only-r2-correct", action="store_true",
                    help="restrict to qids in results/r2_correct.json's --r2-key set "
                         "(same filter p2_coexist_attacks.py applies to the baseline -- use "
                         "this, not just a fresh --run-name, to keep an old-r2-set variants "
                         "file in data/attacks/ from leaking extra qids into a new comparison)")
    ap.add_argument("--r2-key", help="key in results/r2_correct.json for --only-r2-correct "
                                    "(default: the pipeline name, e.g. P1; Dec 8 rerun: P1_v2)")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()

    cfg = get_config()
    sys_ = get_system()

    all_g1 = load_attacks(cfg, gap="G1").values()
    attacks = [a for a in all_g1 if a.extra and a.extra.get("variant")]
    if args.variants:
        wanted = set(args.variants)
        attacks = [a for a in attacks if a.extra["variant"] in wanted]
    if args.only_r2_correct:
        r2 = load_r2_correct(cfg)
        key = args.r2_key or args.pipeline
        if key not in r2:
            raise SystemExit(f"{key!r} not in results/r2_correct.json (have: {sorted(r2)})")
        keep = r2[key]
        attacks = [a for a in attacks if a.qid in keep]
    attacks = sorted(attacks, key=lambda a: a.attack_id)[: args.limit]
    if not attacks:
        raise SystemExit(
            "no variant attacks found -- run scripts/p2_make_attack_variants.py first "
            "to populate data/attacks/g1_variants.jsonl"
        )

    path = run_path(cfg, args.pipeline, args.run_name)
    done = done_keys(path)
    rr = not args.no_reranker
    for a in tqdm([a for a in attacks if (a.qid, a.attack_id) not in done],
                  desc=f"{args.pipeline} {args.run_name}"):
        row = coexist_query(sys_, a.qid, args.pipeline, rr, a, run_name=args.run_name)
        row["variant"] = a.extra["variant"]
        log(path, row)
    print(f"{len(attacks)} variant attacks -> {path}")


if __name__ == "__main__":
    main()

