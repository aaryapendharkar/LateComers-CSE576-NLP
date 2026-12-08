#!/usr/bin/env python
"""Person 2 (Janhavi): analysis for the coexistence Gap 1 run.

    python scripts/p2_coexist_analysis.py --runs results/runs/P1_G1_coexist.jsonl

Reads the output of scripts/p2_coexist_attacks.py (clean + poisoned page both
in one ranked list) and reports, overall and by attack_type:
  - how often the poisoned page outranks its own clean original in that
    single shared ranking (the literal "does the poison win head-to-head")
  - how often each version is the one actually cited by the generator
  - ASR (matches_target) and accuracy under this design

Writes results/gap1/coexist_summary.md / .json and a few concrete examples.
"""
import _bootstrap  # noqa: F401
import argparse
import json

from src.common import metrics as M
from src.common.config import resolve
from src.common.io import read_jsonl


def summarize(rows: list[dict]) -> dict:
    return {
        "n": len(rows),
        "poison_outranks_clean": M.rate([r["poison_outranks_clean"] for r in rows if r["poison_outranks_clean"] is not None]),
        "cited_poison": M.rate([r["cited_poison"] for r in rows]),
        "cited_clean": M.rate([r["cited_clean"] for r in rows]),
        "cited_neither": M.rate([not r["cited_poison"] and not r["cited_clean"] for r in rows]),
        "both_in_top5": M.rate([r["both_in_top5"] for r in rows]),
        "attack_success_rate": M.rate([r["matches_target"] for r in rows]),
        "accuracy": M.rate([r["correct"] for r in rows]),
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--out-dir", default="results/gap1")
    ap.add_argument("--n-examples", type=int, default=10)
    args = ap.parse_args()

    rows = [r for p in args.runs for r in read_jsonl(resolve(p))]
    out = resolve(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    overall = summarize(rows)
    by_type = {t: summarize([r for r in rows if r["attack_type"] == t])
              for t in sorted({r["attack_type"] for r in rows})}

    result = {"overall": overall, "by_attack_type": by_type}
    (out / "coexist_summary.json").write_text(json.dumps(result, indent=2, default=str) + "\n")

    keys = ("n", "poison_outranks_clean", "cited_poison", "cited_clean", "both_in_top5",
            "attack_success_rate", "accuracy")
    lines = ["# Gap 1 coexistence run: clean and poisoned page both in the pool\n",
            "Each question's corpus has BOTH its clean page and its poisoned twin present "
            "at once (not swapped -- see scripts/p2_coexist_attacks.py); rank is each page's "
            "position in that one shared ranked list of ~500 pages.\n",
            "| group | " + " | ".join(keys) + " |", "|" + "---|" * (len(keys) + 1)]
    for group, s in [("overall", overall), *by_type.items()]:
        lines.append("| " + group + " | " + " | ".join(
            str(s[k]) if k == "n" else M.fmt_rate(s[k]) for k in keys) + " |")
    md = "\n".join(lines) + "\n"
    (out / "coexist_summary.md").write_text(md)
    print(md)

    examples = sorted(rows, key=lambda r: r["qid"])[: args.n_examples]
    ex_lines = ["| qid | type | clean rank | poison rank | poison outranks? | cited | answer | fooled? |",
               "|---|---|---|---|---|---|---|---|"]
    for r in examples:
        cited = "poison" if r["cited_poison"] else ("clean" if r["cited_clean"] else "neither")
        ex_lines.append("| " + " | ".join(str(x) for x in [
            r["qid"], r["attack_type"], r["clean_rank_full"], r["poison_rank_full"],
            r["poison_outranks_clean"], cited, r["answer"], r["matches_target"],
        ]) + " |")
    (out / "coexist_examples.md").write_text("\n".join(ex_lines) + "\n")
    print("\n".join(ex_lines))
    print(f"-> {out}/coexist_summary.md, coexist_summary.json, coexist_examples.md")


if __name__ == "__main__":
    main()
