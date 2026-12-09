#!/usr/bin/env python
"""Person 2 (Janhavi): experimental Gap 1 attack VARIANTS -> data/attacks/g1_variants.jsonl.

Follow-up to the coexistence experiment (p2_coexist_attacks.py): once the
clean page can't be erased from the pool, attack success rate drops from
~55% (swap) to ~13% (coexist). This generates twelve variants of the same
attack-design levers (src/attacks/tables/variants.py) to see which one, if
any, claws some of that back -- WITHOUT touching data/attacks/g1.jsonl, the
real reported 99, or any file another teammate owns.

No render step: the project currently runs with p1_text_source == "standin",
so PageStore renders a poisoned page's text on the fly from Attack.edit
(src/pipelines/pages.py -> _virtual_doc). No manifest/page entry is needed.

    python scripts/p2_make_attack_variants.py --only-r2-correct P1   # same qid set as the official 99
    python scripts/p2_make_attack_variants.py --limit 5              # small first

    # Dec 8 rerun (neutral numbered page labels, PR #21's field_old/field_new
    # fix -> title_cell_combo variant, 38-question P1_v2 r2-correct set):
    python scripts/p2_make_attack_variants.py --only-r2-correct P1_v2 --out data/attacks/g1_variants_v2.jsonl

--only-r2-correct takes whatever key is in results/r2_correct.json (P1, P2,
P3, or the Dec 8 P1_v2 rerun) -- no code change needed here to switch sets.
"""
import _bootstrap  # noqa: F401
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

    # Sanity check before writing: every record must round-trip through the
    # shared schema's own validation (same check io.load_attacks() will run).
    bad = []
    for a in attacks:
        try:
            Attack.from_dict(a.to_dict())
        except Exception as e:  # pragma: no cover - should never happen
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
