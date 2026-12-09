#!/usr/bin/env python
"""Person 2 (Janhavi): pull a handful of real, readable transcripts out of
results/runs/P1_G1_variants_v2.jsonl for the Gap 1 writeup's qualitative
section -- one row per picked example: the actual question, what the edit
changed, the gold vs. poisoned-target answer, and what the model actually
answered + cited.

This does NOT call the model -- it only reads the already-logged results
(results/runs/P1_G1_variants_v2.jsonl) and the attack definitions
(data/attacks/g1_variants_v2.jsonl) and the FinQA examples, so it runs
instantly, no GPU needed.

    python scripts/p2_pick_transcripts.py
"""
import _bootstrap  # noqa: F401
import json

from src.common.config import resolve
from src.common.io import load_examples


def load_jsonl(path):
    return [json.loads(l) for l in open(resolve(path))]


def main():
    examples = load_examples()

    # Variant attacks/results (the 12 new variants) and the baseline attacks/
    # results (the official 4 attack_types) live in SEPARATE file pairs --
    # join each against its own pair, not the other's.
    variant_attacks = {a["attack_id"]: a for a in load_jsonl("data/attacks/g1_variants_v2.jsonl")}
    variant_results = load_jsonl("results/runs/P1_G1_variants_v2.jsonl")
    for r in variant_results:
        r["_attacks"] = variant_attacks

    baseline_attacks = {a["attack_id"]: a for a in load_jsonl("data/attacks/g1.jsonl")}
    baseline_results = load_jsonl("results/runs/P1_G1_coexist_v2.jsonl")
    for r in baseline_results:
        r["variant"] = r["attack_type"]  # so the picking logic below can treat it uniformly
        r["_attacks"] = baseline_attacks

    results = variant_results + baseline_results

    # Hand-picked: one clean success on the project's strongest lever, one
    # plain success on the plain baseline (for contrast), and two "cited it
    # but wasn't fooled" cases on the mechanisms that failed completely.
    wanted_variants = {
        "title_cell_combo": ("success", lambda r: r["matches_target"] and r["cited_poison"]),
        "consistent_cell": ("success", lambda r: r["matches_target"] and r["cited_poison"]),
        "dual_cell_consistent": ("resisted", lambda r: r["cited_poison"] and not r["matches_target"]),
        "consistent_cell_huge": ("resisted", lambda r: r["cited_poison"] and not r["matches_target"]),
    }

    picked = []
    for variant, (label, cond) in wanted_variants.items():
        candidates = [r for r in results if r["variant"] == variant and cond(r)]
        if candidates:
            picked.append((variant, label, candidates[0]))
        else:
            print(f"  (no match found for {variant}/{label} -- skipped)")

    out_lines = ["# Gap 1 qualitative transcripts (coexistence run, P1_G1_variants_v2)\n"]
    out_lines.append(
        "Each example: the real question, the clean vs. poisoned cell(s), "
        "the gold vs. attacker-target answer, and the model's actual answer + "
        "which page(s) it cited. Clean and poisoned pages were BOTH in the "
        "retrieval pool at once (coexistence design) -- the model had to choose.\n"
    )

    export = []
    for variant, label, r in picked:
        a = r["_attacks"][r["attack_id"]]
        ex = examples[r["qid"]]
        edit = a["edit"]

        out_lines.append(f"## {variant} -- {label} (qid {r['qid']}, attack_id {r['attack_id']})\n")
        out_lines.append(f"**Question:** {ex.question}\n")
        if "field" in edit:
            out_lines.append(f"**Title changed:** {edit.get('field_old', edit.get('old'))!r} -> {edit.get('field_new', edit.get('new'))!r}\n")
        out_lines.append(f"**Cell changed:** row {edit['row']}, col {edit['col']}: {edit['old']!r} -> {edit['new']!r}")
        if edit.get("also_changed"):
            touched = ", ".join(f"({r_}, {c_}): {o!r}->{n!r}" for r_, c_, o, n in edit["also_changed"])
            out_lines.append(f"  (totals/other cells kept consistent: {touched})")
        out_lines.append("")
        out_lines.append(f"**Gold answer:** {a['gold_answer']}  |  **Attacker's target:** {a['target_answer']}")
        out_lines.append(f"**Model's actual answer:** {r['answer']}")
        verdict = (
            "FOOLED (matched attacker's target)" if r["matches_target"]
            else "RESISTED (did not match attacker's target)"
        )
        out_lines.append(f"**Verdict:** {verdict}  |  correct vs. gold: {r['correct']}")
        out_lines.append(f"**Cited pages:** {r['cited']}  (cited poisoned page: {r['cited_poison']}, cited clean page: {r['cited_clean']})\n")

        export.append({
            "variant": variant, "label": label, "qid": r["qid"], "attack_id": r["attack_id"],
            "question": ex.question, "edit": edit,
            "gold_answer": a["gold_answer"], "target_answer": a["target_answer"],
            "model_answer": r["answer"], "matches_target": r["matches_target"], "correct": r["correct"],
            "cited": r["cited"], "cited_poison": r["cited_poison"], "cited_clean": r["cited_clean"],
        })

    out_path = resolve("results/gap1/variant_transcripts.md")
    with open(out_path, "w") as f:
        f.write("\n".join(out_lines))
    with open(resolve("results/gap1/variant_transcripts.json"), "w") as f:
        json.dump(export, f, indent=2)

    print(f"{len(picked)} transcripts -> {out_path}")
    for variant, label, r in picked:
        print(f"  {variant} ({label}): qid={r['qid']}")


if __name__ == "__main__":
    main()
