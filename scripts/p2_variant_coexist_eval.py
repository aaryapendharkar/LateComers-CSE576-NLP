#!/usr/bin/env python
"""Person 2 (Janhavi): run the attack-design VARIANTS through the same
coexistence harness as the baseline, to see which variant (if any) raises
attack success rate once the clean page can't be removed from the pool.

Reuses coexist_query() from p2_coexist_attacks.py unchanged (same retrieval /
rerank / generation path, same corpus = clean_corpus + [poison_pid]) so the
variant numbers are directly comparable to results/runs/P1_G1_coexist.jsonl.
Only loads attacks tagged with extra["variant"] (built by
p2_make_attack_variants.py / src/attacks/tables/variants.py) -- the official
99 in g1.jsonl are untouched and not re-run here.

    python scripts/p2_variant_coexist_eval.py --pipeline P1 --limit 5   # small first
    python scripts/p2_variant_coexist_eval.py --pipeline P1             # full run

Needs the real backend (GPU) for real numbers; configs/local.yaml with
pipelines.backend: mock dry-runs the code locally first (numbers meaningless).

Output: results/runs/<P>_G1_variants.jsonl. Analyse with
scripts/p2_variant_analysis.py (same script also handles the baseline file,
so it can print both groups side by side).
"""
import _bootstrap  # noqa: F401
import argparse

from _runlog import done_keys, log, run_path, tqdm
from p2_coexist_attacks import coexist_query
from src.common.config import get_config
from src.common.io import load_attacks
from src.pipelines.run import get_system


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pipeline", default="P1", choices=["P1", "P2", "P3"])
    ap.add_argument("--no-reranker", action="store_true")
    ap.add_argument("--run-name", default="G1_variants")
    ap.add_argument("--variants", nargs="*", help="restrict to these extra['variant'] tags")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()

    cfg = get_config()
    sys_ = get_system()

    all_g1 = load_attacks(cfg, gap="G1").values()
    attacks = [a for a in all_g1 if a.extra and a.extra.get("variant")]
    if args.variants:
        wanted = set(args.variants)
        attacks = [a for a in attacks if a.extra["variant"] in wanted]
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
