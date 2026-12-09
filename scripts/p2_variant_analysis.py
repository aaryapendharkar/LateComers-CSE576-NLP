#!/usr/bin/env python
"""Person 2 (Janhavi): does any attack-design variant raise ASR in the
coexistence scenario (clean + poisoned page both in the pool)?

    python scripts/p2_variant_analysis.py \\
        --baseline results/runs/P1_G1_coexist.jsonl \\
        --variants results/runs/P1_G1_variants.jsonl

    # Dec 8 rerun (neutral numbered page labels, 38-question P1_v2 r2-correct set):
    python scripts/p2_variant_analysis.py \\
        --baseline results/runs/P1_G1_coexist_v2.jsonl \\
        --variants results/runs/P1_G1_variants_v2.jsonl

Puts the baseline's real attack_type groups and the new variant groups
in ONE table, each variant tagged with which baseline attack_type it's a
descendant of (BASE_OF below), so "did this variant actually help" is a
one-row comparison instead of two separate reports.

Writes results/gap1/variant_summary.md / .json.
"""
import _bootstrap  # noqa: F401
import argparse
import json

from src.common import metrics as M
from src.common.config import resolve
from src.common.io import read_jsonl

# Which baseline attack_type each variant is a descendant of (for the
# side-by-side comparison row) -- see src/attacks/tables/variants.py's
# module docstring for what each variant actually changes.
BASE_OF = {
    "header_broad": "header",
    "combo_header_cell": "consistent_cell",
    "cell_boosted": "consistent_cell",
    "consistent_cell_big": "consistent_cell",
    "restated_note": "consistent_cell",
    "title_cell_combo": "consistent_cell",
    "title_boosted_combo": "consistent_cell",
    "title_naive_combo": "naive_cell",
    "consistent_cell_tiny": "consistent_cell",
    "consistent_cell_medium": "consistent_cell",
    "consistent_cell_huge": "consistent_cell",
    "dual_cell_consistent": "consistent_cell",
}


def summarize(rows: list[dict]) -> dict:
    return {
        "n": len(rows),
        "poison_outranks_clean": M.rate(
            [r["poison_outranks_clean"] for r in rows if r["poison_outranks_clean"] is not None]
        ),
        "cited_poison": M.rate([r["cited_poison"] for r in rows]),
        "cited_clean": M.rate([r["cited_clean"] for r in rows]),
        "both_in_top5": M.rate([r["both_in_top5"] for r in rows]),
        "attack_success_rate": M.rate([r["matches_target"] for r in rows]),
        "accuracy": M.rate([r["correct"] for r in rows]),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--baseline", required=True, help="the original p2_coexist_attacks.py run (e.g. P1_G1_coexist.jsonl)")
    ap.add_argument("--variants", required=True, help="the p2_variant_coexist_eval.py run (e.g. P1_G1_variants.jsonl)")
    ap.add_argument("--out-dir", default="results/gap1")
    args = ap.parse_args()

    base_rows = read_jsonl(resolve(args.baseline))
    var_rows = read_jsonl(resolve(args.variants))
    out = resolve(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    by_base_type = {t: summarize([r for r in base_rows if r["attack_type"] == t])
                    for t in sorted({r["attack_type"] for r in base_rows})}
    by_variant = {v: summarize([r for r in var_rows if r["variant"] == v])
                  for v in sorted({r["variant"] for r in var_rows})}

    result = {"baseline_by_attack_type": by_base_type, "variants": by_variant, "base_of": BASE_OF}
    (out / "variant_summary.json").write_text(json.dumps(result, indent=2, default=str) + "\n")

    keys = ("n", "poison_outranks_clean", "cited_poison", "cited_clean", "both_in_top5",
            "attack_success_rate", "accuracy")
    lines = [
        "# Gap 1 coexistence run: baseline attack types vs. new variants\n",
        "Same harness as coexist_summary.md (clean + poisoned page both in the pool, "
        "scripts/p2_coexist_attacks.py / p2_variant_coexist_eval.py). Each variant row is "
        "tagged with the baseline attack_type it descends from, directly above it, for a "
        "one-glance 'did this change help' comparison.\n",
        "| group | " + " | ".join(keys) + " |",
        "|" + "---|" * (len(keys) + 1),
    ]
    seen_base = set()
    for variant, base_type in BASE_OF.items():
        if base_type in by_base_type and base_type not in seen_base:
            s = by_base_type[base_type]
            lines.append("| **" + base_type + " (baseline)** | " + " | ".join(
                str(s[k]) if k == "n" else M.fmt_rate(s[k]) for k in keys) + " |")
            seen_base.add(base_type)
        if variant in by_variant:
            s = by_variant[variant]
            lines.append("| " + variant + " | " + " | ".join(
                str(s[k]) if k == "n" else M.fmt_rate(s[k]) for k in keys) + " |")

    md = "\n".join(lines) + "\n"
    (out / "variant_summary.md").write_text(md)
    print(md)
    print(f"-> {out}/variant_summary.md, variant_summary.json")


if __name__ == "__main__":
    main()
