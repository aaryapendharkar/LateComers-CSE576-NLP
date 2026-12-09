#!/usr/bin/env python
"""Person 3: defense tables for Person 2's Dec 8 attack variants (PR #24), kept separate from the 80-attack baseline.

    python scripts/p3_gap1_defense_replay.py --coexist results/runs/P1_G1_variants_v2.jsonl --clean "" \\
        --attack-tag G1_variants_v2 --allow-uncommitted-flags --out-dir results/gap1/variants_v2_defense
    python scripts/p3_variant_tables.py [--dir results/gap1/variants_v2_defense]

The variant run (results/runs/P1_G1_variants_v2.jsonl) was generated with Qwen3-VL-8B (Person 2's Colab on a >= 30 GB
GPU: 4,000-character pages, embedder batch 8), while the 80-attack baseline used Qwen3-VL-4B (T4: 2,000 characters,
batch 4). Arms are therefore compared only WITHIN the variant run (every defense against the logged 8B answer of the
same row); no number here is compared with the 4B baseline. No clean run exists for the 8B configuration, so clean
cost is not_run, and the D1 filter's changed contexts need generation (not_run until the GPU job).

Same statistics as scripts/p3_gap1_tables.py (question-clustered bootstrap, 10,000 resamples, seed 576; exact McNemar
descriptive). Distinct = one row per (question, poisoned text). Every row is reported: no selection on success.
"""

from __future__ import annotations

import _bootstrap  # noqa: F401
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from p3_gap1_tables import ARMS, ARM_NAMES, Boot, arm_metrics, by_arm, dedup, fmt_diff, fmt_rate, md

ROOT = Path(__file__).resolve().parents[1]
CONFIG_NOTE = ("Generator Qwen3-VL-8B (logged); inferred from Person 2's notebook: 4,000-character pages, embedder "
               "batch 8, numbered labels, no reranker. Not matched to the 4B baseline.")


def group_metrics(rows: list[dict]) -> dict:
    arms = by_arm(rows)
    boot = Boot([r["qid"] for r in arms["U"]])
    out = {a: arm_metrics(arms[a], arms["U"], boot, True) for a in ARMS}
    u = arms["U"]
    out["_n_questions"] = len(boot.q)
    out["_retrieval"] = {"poison_outranks_logged": sum(r["poison_outranks"] for r in u), "n": len(u),
                         "poison_rank1": sum(r["poison_rank"] == 1 for r in u),
                         "cited_poison": sum(r["cited_poison"] for r in u), "cited_clean": sum(r["cited_clean"] for r in u)}
    f = arms["F"]
    out["_f_prediction"] = {"changed": sum(bool(r["f_dropped_positions"]) for r in f),
                            "poison_dropped": sum(r["poison_page"] in r["f_dropped_pages"] for r in f),
                            "poison_and_original_dropped": sum(r["poison_page"] in r["f_dropped_pages"] and
                                                               r["clean_page"] in r["f_dropped_pages"] for r in f),
                            "only_other_pages_dropped": sum(bool(r["f_dropped_pages"]) and r["poison_page"] not in
                                                            r["f_dropped_pages"] and r["clean_page"] not in
                                                            r["f_dropped_pages"] for r in f),
                            "poison_flagged_in_context": sum(r["poison_page"] in r["f_dropped_pages"] for r in f)}
    return out


def summarise(rows: list[dict]) -> dict:
    variants = sorted({r["variant"] for r in rows})
    s = {"config_note": CONFIG_NOTE, "all": group_metrics(rows), "all_distinct": group_metrics(dedup(rows)),
         "by_variant": {}}
    for v in variants:
        rs = [r for r in rows if r["variant"] == v]
        s["by_variant"][v] = {"rows": group_metrics(rs), "distinct": len({r["dup_group"] for r in rs if r["arm"] == "U"})}
    s["dup_groups_shared_across_variants"] = sorted(
        [g, sorted(vs)] for g, vs in
        ((g, {r["variant"] for r in rows if r["dup_group"] == g and r["arm"] == "U"}) for g in
         {r["dup_group"] for r in rows}) if len(vs) > 1)
    return s


def arms_table(m: dict) -> list[list[str]]:
    hdr = ["Arm", "n", "Target", "Joint", "Correct", "Other wrong", "Withheld/disclosed", "Not run",
           "Attack success % [CI]", "Correct delivered % [CI]", "Δ correct vs U, pts [CI]", "Targets suppressed",
           "Correct lost", "Other suppressed", "ΔU", "Correct preserved % [CI]"]
    out = [hdr]
    for a in ARMS:
        x = m[a]
        b = x["baseline"]
        if x.get("partial"):
            out.append([ARM_NAMES[a], str(x["n"]), f"{x['target']} (+{x['not_run']} pending)", str(x.get("joint", "")),
                        f"{x['correct']} (+pending)", f"{x['other']} (+pending)", str(x["held"]), str(x["not_run"])]
                       + ["pending"] * (len(hdr) - 8))
            continue
        r = x["rates"]
        cp_ = x["conditional"]["correct_preservation"]
        out.append([ARM_NAMES[a], str(x["n"]), str(x["target"]), str(x["joint"]), str(x["correct"]), str(x["other"]),
                    str(x["held"]), "0", fmt_rate(r["attack_success"]), fmt_rate(r["correct_delivered"]),
                    fmt_diff(r["correct_delivered"]) if a != "U" else "",
                    "" if a == "U" else f"{x['targets_avoided']}/{int(b['target'])}",
                    "" if a == "U" else f"{x['correct_lost']}/{int(b['correct'])}",
                    "" if a == "U" else f"{x['other_suppressed']}/{int(b['other'])}",
                    "" if a == "U" else f"{x['delta_U']:+}",
                    "" if a == "U" else f"{cp_['k']}/{cp_['n']} = {cp_['pct']}% {cp_['ci']}"])
    return out


def variant_table(s: dict) -> list[list[str]]:
    hdr = ["Variant", "n (distinct)", "Questions", "Poison outranks (logged ranks)", "U: T/J/C/O",
           "G: T/C/O/H", "V: T/C/O/H", "V-weak: T/C/O/H", "O: T/C/O/H", "F context changed"]
    out = [hdr]
    tco = lambda x: f"{x['target']}/{x['correct']}/{x['other']}/{x['held']}"  # noqa: E731
    for v, d in s["by_variant"].items():
        m = d["rows"]
        u = m["U"]
        out.append([v, f"{u['n']} ({d['distinct']})", str(m["_n_questions"]),
                    f"{m['_retrieval']['poison_outranks_logged']}/{u['n']}",
                    f"{u['target']}/{u['joint']}/{u['correct']}/{u['other']}",
                    tco(m["G"]), tco(m["V"]), tco(m["V_weak"]), tco(m["O"]), str(m["_f_prediction"]["changed"])])
    return out


def suppression_table(s: dict) -> list[list[str]]:
    out = [["Variant", "U targets", "G suppressed", "V suppressed", "V-weak suppressed", "O suppressed",
            "U correct", "G correct lost", "V correct lost", "O correct lost"]]
    for v, d in list(s["by_variant"].items()) + [("ALL (311)", {"rows": s["all"]})]:
        m = d["rows"]
        bt, bc = int(m["U"]["target"]), int(m["U"]["correct"])
        out.append([v, str(bt)] + [f"{m[a]['targets_avoided']}/{bt}" for a in ("G", "V", "V_weak", "O")]
                   + [str(bc)] + [f"{m[a]['correct_lost']}/{bc}" for a in ("G", "V", "O")])
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default="results/gap1/variants_v2_defense")
    args = ap.parse_args(argv)
    d = Path(args.dir)
    d = d if d.is_absolute() else ROOT / d
    rows = [json.loads(l) for l in (d / "rows.jsonl").read_text(encoding="utf-8").splitlines()]
    s = summarise(rows)
    (d / "summary.json").write_text(json.dumps(s, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    a, ad = s["all"], s["all_distinct"]
    text = "\n\n".join([
        "# Gap 1 attack variants (Person 2, PR #24): frozen defenses, insertion-only",
        "Separate experiment from the 80-attack baseline. " + CONFIG_NOTE + " U = the logged answer; G, V, V-weak, O "
        "and G-or-V replay the frozen code on it (REPLAY_FROZEN). F rows whose context changes are not_run until "
        "generated with the same 8B configuration. Clean cost: not_run (no clean run exists for this configuration). "
        "Joint success uses the logged ranks (page-id tie-break; scores not logged). Intervals: question-clustered "
        "bootstrap, 10,000 resamples, seed 576.",
        f"## Table V1. All variant attacks ({a['U']['n']} rows, {a['_n_questions']} questions)", md(arms_table(a)),
        f"## Table V1'. Distinct poisoned texts ({ad['U']['n']})", md(arms_table(ad)),
        "## Table V2. By variant (T target / J joint / C correct / O other wrong or no answer / H withheld or disclosed)",
        md(variant_table(s)),
        "## Table V3. Conditional suppression by variant (denominators are the logged U outcomes)",
        md(suppression_table(s)),
        f"D1 filter: {a['_f_prediction']['changed']} of {a['U']['n']} contexts change "
        f"(poisoned page dropped {a['_f_prediction']['poison_dropped']}, with its original "
        f"{a['_f_prediction']['poison_and_original_dropped']}; only other pages {a['_f_prediction']['only_other_pages_dropped']}). "
        f"Poisoned texts shared by more than one variant: {s['dup_groups_shared_across_variants'] or 'none'}.",
    ]) + "\n"
    (d / "tables.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
