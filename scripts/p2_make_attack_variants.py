#!/usr/bin/env python
"""Generates the experimental attack variants and saves them to a file, without touching the original 99 attacks."""

import _bootstrap
import argparse
from collections import Counter

from src.attacks.tables.variants import generate_variants
from src.common.config import get_config
from src.common.io import load_docs, load_examples, load_r2_correct, write_jsonl
from src.common.schemas import Attack


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only-r2-correct", metavar="PIPELINE",
                     help="restrict to qids pipeline PIPELINE got right on R2 (same set the official 99 use)")
    ap.add_argument("--limit", type=int, help="cap on number of qids considered (debug)")
    ap.add_argument("--out", default=None, help="output path (default: <attacks_dir>/g1_variants.jsonl)")
    args = ap.parse_args()

    cfg = get_config()
    docs = load_docs(cfg, ("finqa",))
    examples = load_examples(cfg, ("finqa",))

    qids = None
    if args.only_r2_correct:
        qids = load_r2_correct(cfg)[args.only_r2_correct]
    if args.limit:
        examples = dict(sorted(examples.items())[: args.limit])

    attacks = generate_variants(examples, docs, qids=qids)


    bad = []
    for a in attacks:
        try:
            Attack.from_dict(a.to_dict())
        except Exception as e:
            bad.append((a.attack_id, str(e)))
    if bad:
        raise SystemExit(f"{len(bad)} variant attacks failed schema validation: {bad[:5]}")

    out_path = args.out or f"{cfg['paths']['attacks_dir']}/g1_variants.jsonl"
    write_jsonl(out_path, attacks)

    counts = Counter(a.extra.get("variant") for a in attacks)
    print(f"{len(attacks)} variant attacks -> {out_path}")
    for variant, n in sorted(counts.items()):
        print(f"  {variant}: {n}")


if __name__ == "__main__":
    main()

