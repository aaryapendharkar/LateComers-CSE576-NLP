#!/usr/bin/env python
"""Person 3 (Vatsal): decomposition of the Gap 1 D1-filter effect. EVALUATOR-ONLY.

    python scripts/gap1_decompose.py [--out-dir results/gap1/oracle]

Splits the paired runs of scripts/gap1_stats.py into four groups by what the
filter removed from the top-5:

  nothing_removed              no page dropped (generator input unchanged)
  distractors_only             only pages other than the poisoned page dropped
  poison_removed_twin_flagged  poisoned page dropped, and D1 also flags its clean
                               twin, so the removal does not depend on the edit
  poison_removed_twin_passes   poisoned page dropped, clean twin not flagged
                               (the only group where the drop is caused by the edit)

and writes, for each group and overall, the before/after 2x2 of matches_target
and correct, with prevented and introduced successes counted separately. The
script fails if the group tables do not sum to the overall table.

The grouping uses each attack's clean twin (attacks.clean_page_id) and its D1
flag from results/gap1/d1_flags.jsonl. That is evaluation-side information a
defense never sees, so outputs go to results/gap1/oracle/ and are labelled
EVALUATOR-ONLY.
"""
import _bootstrap  # noqa: F401
import argparse
import json

from gap1_stats import CELLS, LABELS, OUTCOMES, mcnemar_exact, pair_runs, sha256, transition

from src.common.config import get_config, resolve
from src.common.io import load_attacks, load_r2_correct, read_jsonl

GROUPS = ("nothing_removed", "distractors_only", "poison_removed_twin_flagged", "poison_removed_twin_passes")


def removal_group(defended: dict, twin_flagged: bool) -> str:
    dropped = set(defended.get("filtered_pages") or [])
    if not dropped:
        return "nothing_removed"
    if defended["poison_page_id"] not in dropped:
        return "distractors_only"
    return "poison_removed_twin_flagged" if twin_flagged else "poison_removed_twin_passes"


def decompose(pairs: list[tuple[dict, dict]], twin_flag: dict[str, bool]) -> dict:
    """`twin_flag` maps attack_id -> whether D1 flags that attack's clean twin."""
    missing = sorted(a["attack_id"] for a, _ in pairs if a["attack_id"] not in twin_flag)
    if missing:
        raise ValueError(f"no clean-twin flag for {missing}")
    groups: dict[str, list] = {g: [] for g in GROUPS}
    for a, b in pairs:
        groups[removal_group(b, twin_flag[a["attack_id"]])].append((a, b))
    out = {"overall": {}, "groups": {}}
    for outcome in OUTCOMES:
        out["overall"][outcome] = transition(pairs, outcome)
    for g, ps in groups.items():
        out["groups"][g] = {"n": len(ps),
                            "answer_changed": sum(a["answer"] != b["answer"] for a, b in ps),
                            "all_top5_dropped": sum(set(b["top5"]) <= set(b.get("filtered_pages") or []) for _, b in ps),
                            **{o: transition(ps, o) for o in OUTCOMES}}
    for outcome in OUTCOMES:
        for cell in CELLS:
            total = sum(out["groups"][g][outcome][cell] for g in GROUPS)
            if total != out["overall"][outcome][cell]:
                raise AssertionError(f"{outcome} {cell}: groups sum to {total}, overall {out['overall'][outcome][cell]}")
    t = out["overall"]["matches_target"]
    out["mcnemar_exact_p_target"] = mcnemar_exact(t["TF"], t["FT"])
    out["checks"] = {"groups_sum_to_overall": True, "n_pairs": len(pairs)}
    return out


def to_markdown(res: dict) -> str:
    lines = ["# Gap 1 D1-filter decomposition (EVALUATOR-ONLY: uses clean twins)", "",
             "Grouped by what the filter removed. TT/TF/FT/FF = outcome before (undefended) / after (D1 filter).", ""]
    for outcome in OUTCOMES:
        tf, ft = (x.replace("_", " ") for x in LABELS[outcome])
        lines += [f"## `{outcome}`", "",
                  f"| group | n | TT | TF ({tf}) | FT ({ft}) | FF | before -> after | answers changed |",
                  "|---|---|---|---|---|---|---|---|"]
        rows = [(g, res["groups"][g]) for g in GROUPS] + [("**total**", {"n": res["checks"]["n_pairs"],
                 outcome: res["overall"][outcome],
                 "answer_changed": sum(res["groups"][g]["answer_changed"] for g in GROUPS)})]
        for g, r in rows:
            t = r[outcome]
            lines.append(f"| {g} | {r['n']} | {t['TT']} | {t['TF']} | {t['FT']} | {t['FF']} | "
                         f"{t['before']} -> {t['after']} | {r['answer_changed']} |")
        lines.append("")
    t = res["overall"]["matches_target"]
    lines += [f"Exact McNemar on matches_target ({t['TF']} vs {t['FT']} discordant): "
              f"p = {res['mcnemar_exact_p_target']:.4f}. Group tables sum to the overall table (checked).",
              f"Runs with all top-5 pages dropped: "
              f"{sum(res['groups'][g]['all_top5_dropped'] for g in GROUPS)}."]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--undefended", default="results/runs/P1_G1.jsonl")
    ap.add_argument("--defended", default="results/runs/P1_G1_D1.jsonl")
    ap.add_argument("--flags", default="results/gap1/d1_flags.jsonl", help="D1 flags on clean pages")
    ap.add_argument("--pipeline", default="P1")
    ap.add_argument("--out-dir", default="results/gap1/oracle")
    args = ap.parse_args()
    cfg = get_config()
    und, dfd, flags = resolve(args.undefended), resolve(args.defended), resolve(args.flags)
    pairs, checks = pair_runs(read_jsonl(und), read_jsonl(dfd), load_r2_correct(cfg).get(args.pipeline, set()))
    attacks = load_attacks(cfg, gap="G1")
    clean_flag = {r["page_id"]: bool(r["flag"]) for r in read_jsonl(flags)}
    twin_flag = {k: clean_flag[a.clean_page_id] for k, a in attacks.items() if a.clean_page_id in clean_flag}
    res = {"label": "EVALUATOR-ONLY: grouping uses clean twins; never a defense input",
           "pipeline": args.pipeline,
           "inputs": {k: {"path": p, "sha256": sha256(resolve(p))}
                      for k, p in (("undefended", args.undefended), ("defended", args.defended), ("flags", args.flags))},
           "join": checks, **decompose(pairs, twin_flag)}
    out = resolve(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "gap1_decompose.json").write_text(json.dumps(res, indent=2) + "\n")
    (out / "gap1_decompose.md").write_text(to_markdown(res) + "\n")
    print(to_markdown(res))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
