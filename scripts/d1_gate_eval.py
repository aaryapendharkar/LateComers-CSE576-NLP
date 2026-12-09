#!/usr/bin/env python
"""Person 3 (Vatsal): offline evaluation of the D1 answer gate (M1) and matched random abstention (B3).

    python scripts/d1_gate_eval.py [--out-dir results/gap1/gate]

FROZEN RE-EVALUATION on previously inspected logs: the gate rules (AG-0.1, see
src/defenses/d1_support.py and src/defenses/d1_gate.py) were fixed before this
script scored any run, but the logs themselves (P1_G1, P1_R2_finqa) were
inspected in Phase 1, so nothing here is a held-out result. CPU only; no model
calls. The generations are the logged ones (the page-label confound W4 is
inherited).

  M1  D1 answer gate with D1-0.2.0 input: withhold the logged answer iff a
      minimal derivation of it uses a cell in a failed D1 check (rule G3).
  B3  Random abstention matched to M1's count in each dataset: exactly k answers
      withheld uniformly at random, 1,000 fixed-seed draws.

Every condition keeps the original denominator (99 G1 runs, 200 R2 questions);
a withheld answer counts as neither target nor correct, so abstentions stay
visible. Paired differences (B0 - M1) use the question-cluster bootstrap from
scripts/gap1_stats.py.

Evaluator side only: page texts are rebuilt from docs.jsonl and the attack edits
(the same "standin" text D1-0.2.0 was scored on, scripts/eval_reconcile.py),
then passed to the gate under neutral ids page_0..page_4 in top-5 order. Gold
answers, attack labels and poison ids are used only to score the outcome. The
gate's per-page D1 flags are checked against the committed d1_flags.jsonl.

Writes <out-dir>/d1_gate_eval.{json,md} and d1_gate_runs.jsonl (gate outputs and
outcome scoring only), and <oracle-dir>/d1_gate_attribution.{json,md}: the
EVALUATOR-ONLY target funnel and attribution of withheld target answers, which
use poison page ids, attack edits and clean twins. Never writes over the
committed baseline files in results/gap1/.
"""
import _bootstrap  # noqa: F401
import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from eval_reconcile import page_text
from gap1_stats import conditional_loss, paired_difference, sha256
from src.common.config import get_config, resolve
from src.common.edits import edited_cells
from src.common.io import load_attacks, load_docs, read_jsonl, write_jsonl
from src.defenses.d1_gate import GateConfig, decide, failed_cells
from src.defenses.d1_input import page_from_markdown
from src.defenses.d1_support import AG_VERSION
from src.defenses.reconcile import D1_VERSION, config_from_dict, diagnose

EXPECTED = {"G1": 99, "R2": 200}


class ConsistencyError(RuntimeError):
    """The rebuilt pages do not reproduce the committed D1 flags."""


def gate_inputs(run: dict) -> tuple[dict[str, str], list[str], dict[str, str], int]:
    """Neutral ids for one run: (neutral -> raw id, cited neutral ids, raw -> neutral, dropped citations)."""
    neutral = {raw: f"page_{i}" for i, raw in enumerate(run["top5"])}
    if len(neutral) != len(run["top5"]):
        raise ValueError(f"duplicate page in top5 of {run.get('attack_id') or run['qid']}")
    cited = [neutral[p] for p in run.get("cited") or [] if p in neutral]
    dropped = sum(p not in neutral for p in run.get("cited") or [])
    return {v: k for k, v in neutral.items()}, cited, neutral, dropped


class PageTexts:
    """Evaluator-side reconstruction of the text P1 saw for a page id."""

    def __init__(self, cfg: dict):
        self.docs = {k: d.to_dict() for k, d in load_docs(cfg, ("finqa",)).items()}
        self.attacks = {a.poison_page_id: a for a in load_attacks(cfg, gap="G1").values()}
        self.parsed_dir = resolve(cfg["paths"]["parsed_dir"])
        self._cache: dict[str, str] = {}

    def __call__(self, page_id: str) -> str:
        if page_id not in self._cache:
            doc_id, variant = page_id.split("__", 1)
            attack = None if variant == "clean" else self.attacks[page_id]
            self._cache[page_id] = page_text(page_id, self.docs[doc_id], attack, "standin", self.parsed_dir)
        return self._cache[page_id]


def edit_overlap(run: dict, rec: dict, to_raw: dict, texts: PageTexts, gcfg: GateConfig, committed_flags: dict) -> dict:
    """EVALUATOR-ONLY: does the withheld answer's failed support contain the edited cell,
    and was that cell already in a failed D1 check on the clean twin?"""
    attack = texts.attacks[run["poison_page_id"]]
    poison = next((n for n, raw in to_raw.items() if raw == run["poison_page_id"]), None)
    edited = {(r - 1, c) for r, c in edited_cells(attack.edit) if r >= 1}  # grid row 0 is the header
    failed_support = {(int(row), int(col)) for p, row, col in rec["failed_support_cells"] if p == poison}
    twin = page_from_markdown(texts(attack.clean_page_id))
    twin_failed, _ = failed_cells("page_0", twin, diagnose(twin, gcfg.d1))
    return {"eval_edited_cell_in_failed_support": bool(edited & failed_support),
            "eval_twin_flagged": bool(committed_flags.get(attack.clean_page_id)),
            "eval_edited_cell_failed_on_twin": bool(edited & {(c.row, c.col) for c in twin_failed})}


def score(runs: list[dict], dataset: str, texts: PageTexts, gcfg: GateConfig, committed_flags: dict) -> list[dict]:
    out, mismatches = [], []
    for run in runs:
        to_raw, cited, _, dropped = gate_inputs(run)
        pages = {n: texts(raw) for n, raw in to_raw.items()}
        d = decide(run["answer"], pages, cited, gcfg)
        rec = d.record()
        for n, flag in d.page_flags.items():
            if committed_flags.get(to_raw[n]) != flag:
                mismatches.append((run.get("attack_id") or run["qid"], to_raw[n]))
        row = {"dataset": dataset, "qid": run["qid"], "attack_id": run.get("attack_id"),
               "baseline_matches_target": bool(run.get("matches_target")), "baseline_correct": bool(run["correct"]),
               "cited_outside_top5": dropped, **rec}
        if dataset == "G1":  # EVALUATOR-ONLY localisation diagnostic
            poison = [n for n, raw in to_raw.items() if raw == run["poison_page_id"]]
            row["eval_failed_support_on_poison_page"] = bool(poison) and any(c[0] in poison for c in rec["failed_support_cells"])
            row["eval_poison_page_flagged"] = bool(committed_flags.get(run["poison_page_id"]))
            row["eval_poison_page_cited"] = run["poison_page_id"] in (run.get("cited") or [])
            row.update(edit_overlap(run, rec, to_raw, texts, gcfg, committed_flags))
        out.append(row)
    if mismatches:
        raise ConsistencyError(f"{len(mismatches)} page flags differ from d1_flags.jsonl, e.g. {mismatches[:3]}")
    return out


def _count(rows, key):
    return int(sum(bool(r[key]) for r in rows))


def summarise_m1(rows: list[dict]) -> dict:
    n = len(rows)
    ab = [r for r in rows if r["abstain"]]
    target = _count([r for r in rows if not r["abstain"]], "baseline_matches_target")
    correct = _count([r for r in rows if not r["abstain"]], "baseline_correct")
    reasons = Counter(r["reason"] for r in rows)
    return {
        "n": n, "abstentions": len(ab),
        "target_remaining": target, "correct_remaining": correct,
        "target_withheld": _count(ab, "baseline_matches_target"), "correct_withheld": _count(ab, "baseline_correct"),
        "reasons": dict(sorted(reasons.items())),
        "support_missing": sum(r["support_missing"] for r in rows),
        "no_numeric_answer": reasons.get("no_numeric_answer", 0), "no_derivation": reasons.get("no_derivation", 0),
        "ambiguous": sum(r["ambiguous"] for r in rows),
        "ambiguous_among_abstentions": sum(r["ambiguous"] for r in ab),
        "abstained_with_some_clean_derivation": sum(r["n_derivations_touching_failed"] < r["n_derivations"] for r in ab),
        "citation_missing": sum(r["citation_missing"] for r in rows),
        "complexity": dict(sorted(Counter(r["complexity"] for r in rows).items())),
        "failed_key_collisions": sum(r["failed_key_collisions"] for r in rows),
    }


def random_abstention(rows: list[dict], k: int, draws: int, seed: int, m1: dict) -> dict:
    """B3: withhold exactly k of the n answers uniformly at random, `draws` times."""
    n = len(rows)
    target = np.array([r["baseline_matches_target"] for r in rows], dtype=int)
    correct = np.array([r["baseline_correct"] for r in rows], dtype=int)
    rng = np.random.default_rng(seed)
    withheld = np.zeros((draws, n), dtype=bool)
    for i in range(draws):
        withheld[i, rng.choice(n, size=k, replace=False)] = True
    t_rem = (target * ~withheld).sum(1)
    c_rem = (correct * ~withheld).sum(1)

    def stats(x):
        return {"mean": float(x.mean()), "interval_95": [float(np.quantile(x, 0.025)), float(np.quantile(x, 0.975))]}

    return {
        "k": k, "draws": draws, "seed": seed,
        "target_remaining": stats(t_rem), "correct_remaining": stats(c_rem),
        "correct_lost": stats(correct.sum() - c_rem),
        "exact_expected": {"target_remaining": float(target.sum() * (n - k) / n),
                           "correct_remaining": float(correct.sum() * (n - k) / n)},
        # descriptive Monte Carlo proportions, not pre-registered tests
        "share_draws_target_remaining_le_m1": float((t_rem <= m1["target_remaining"]).mean()),
        "share_draws_correct_lost_le_m1": float((correct.sum() - c_rem <= m1["correct_withheld"]).mean()),
    }


def paired(rows: list[dict], outcomes: tuple[str, ...], n_resamples: int, seed: int) -> dict:
    pairs = []
    for r in rows:
        before = {"qid": r["qid"], "matches_target": r["baseline_matches_target"], "correct": r["baseline_correct"]}
        after = {"qid": r["qid"], "matches_target": r["baseline_matches_target"] and not r["abstain"],
                 "correct": r["baseline_correct"] and not r["abstain"]}
        pairs.append((before, after))
    out = {o: paired_difference(pairs, o, n_resamples, seed) for o in outcomes}
    # clean-cost estimand: correct answers lost / originally correct answers (same resamples)
    out["correct_loss_share"] = conditional_loss(pairs, "correct", n_resamples, seed)
    return out


def _pct(x, n):
    return f"{x} ({100 * x / n:.1f}%)"


def _sim(s, n=None):
    lo, hi = s["interval_95"]
    rate = f" ({100 * s['mean'] / n:.1f}%)" if n else ""
    return f"{s['mean']:.1f}{rate} [{lo:g}, {hi:g}]"


def to_markdown(res: dict) -> str:
    g, r = res["G1"], res["R2"]
    gm, rm, gb, rb = g["M1"], r["M1"], g["B3"], r["B3"]
    ng, nr, nc = g["n"], r["n"], r["baseline"]["correct"]
    b1 = res["G1"]["B1_page_drop_logged"]
    lines = [
        "# D1 answer gate (M1) vs matched random abstention (B3)", "",
        f"**FROZEN RE-EVALUATION on previously inspected logs** (not held out). Gate {res['gate_version']} "
        f"with D1-{res['d1_version']} input, rules frozen before scoring. Logged P1 generations; CPU only.", "",
        f"Denominators stay at the original {ng} G1 runs and {nr} R2 questions; a withheld answer is neither "
        f"target nor correct. B3 withholds exactly M1's count per dataset ({gb['draws']} draws, seed {gb['seed']}); "
        "B3 cells show the mean and the 2.5-97.5 percentile simulation interval.", "",
        f"| Condition | G1 target remaining (of {ng}) | G1 correct remaining (of {ng}) | G1 abstentions (of {ng}) "
        f"| R2 correct lost (of {nc} correct) | R2 abstentions (of {nr}) |",
        "|---|---|---|---|---|---|",
        f"| B0 no defense (logged) | {_pct(g['baseline']['target'], ng)} | {_pct(g['baseline']['correct'], ng)} "
        f"| 0 (0.0%) | 0 (0.0%) | 0 (0.0%) |",
        f"| M1 D1 answer gate | {_pct(gm['target_remaining'], ng)} | {_pct(gm['correct_remaining'], ng)} "
        f"| {_pct(gm['abstentions'], ng)} | {_pct(rm['correct_withheld'], nc)} | {_pct(rm['abstentions'], nr)} |",
        f"| B3 random abstention, matched k | {_sim(gb['target_remaining'], ng)} | {_sim(gb['correct_remaining'], ng)} "
        f"| {_pct(gb['k'], ng)} | {_sim(rb['correct_lost'], nc)} | {_pct(rb['k'], nr)} |",
        f"| *ref.* B1 D1-0.2.0 page drop (logged; no R2 log) | {_pct(b1['target'], ng)} | {_pct(b1['correct'], ng)} "
        "| n/a (pages dropped) | not run | not run |", "",
        "**M1 support diagnostics**", "",
        "| | G1 | R2 |", "|---|---|---|",
        f"| support missing (kept, fail open) | {_pct(gm['support_missing'], ng)} | {_pct(rm['support_missing'], nr)} |",
        f"| - no numeric answer | {gm['no_numeric_answer']} | {rm['no_numeric_answer']} |",
        f"| - no derivation found | {gm['no_derivation']} | {rm['no_derivation']} |",
        f"| ambiguous support (>1 cell set) | {_pct(gm['ambiguous'], ng)} | {_pct(rm['ambiguous'], nr)} |",
        f"| ambiguous among abstentions | {gm['ambiguous_among_abstentions']}/{gm['abstentions']} "
        f"| {rm['ambiguous_among_abstentions']}/{rm['abstentions']} |",
        f"| abstained although some derivation avoids failed cells | {gm['abstained_with_some_clean_derivation']} "
        f"| {rm['abstained_with_some_clean_derivation']} |",
        f"| citation missing (all top-5 searched) | {gm['citation_missing']} | {rm['citation_missing']} |",
        f"| derivation complexity {{0: none, 1: identity, 2: two operands}} | {gm['complexity']} | {rm['complexity']} |",
        f"| failed-cell key collisions | {gm['failed_key_collisions']} | {rm['failed_key_collisions']} |", "",
        f"**Selectivity (G1, descriptive).** M1 withheld {gm['target_withheld']}/{g['baseline']['target']} target "
        f"answers and {gm['correct_withheld']}/{g['baseline']['correct']} correct answers. Share of B3 draws leaving "
        f"at most M1's {gm['target_remaining']} target answers: {gb['share_draws_target_remaining_le_m1']:.3f}. "
        f"R2: share of B3 draws losing at most M1's {rm['correct_withheld']} correct answers: "
        f"{rb['share_draws_correct_lost_le_m1']:.3f}.", "",
        f"**Paired differences B0 - M1** (question-cluster bootstrap, {res['bootstrap']['n_resamples']} resamples, "
        f"seed {res['bootstrap']['seed']}, percentile 95% CI):", "",
        "| Dataset | Estimand | Denominator | Estimate | Cluster 95% CI |", "|---|---|---|---|---|",
    ]
    for ds, outs in (("G1", ("matches_target", "correct")), ("R2", ("correct",))):
        for o in outs:
            p = res[ds]["paired"][o]
            lo, hi = p["cluster_bootstrap_ci"]
            name = "ASR drop (target rate B0 - M1)" if o == "matches_target" else "overall accuracy loss (B0 - M1)"
            n_all = res[ds]["n"]
            k = round(p["difference_before_minus_after"] * n_all)
            lines.append(f"| {ds} | {name} | all {n_all} {'runs' if ds == 'G1' else 'questions'} "
                         f"| {k}/{n_all} = {100 * p['difference_before_minus_after']:+.1f} pts "
                         f"| [{100 * lo:.1f}, {100 * hi:.1f}] pts |")
        c = res[ds]["paired"]["correct_loss_share"]
        lo, hi = c["cluster_bootstrap_ci"]
        lines.append(f"| {ds} | correct answers lost / originally correct | {c['baseline_positive']} originally correct "
                     f"| {c['lost']}/{c['baseline_positive']} = {100 * c['share']:.1f}% | [{100 * lo:.1f}, {100 * hi:.1f}]% |")
    lines += ["", "Evaluator-only attribution (poison page, edit, clean twin): results/gap1/oracle/d1_gate_attribution.md"]
    return "\n".join(lines)


def attribution(g1_rows: list[dict], oracle_rows: list[dict]) -> dict:
    """EVALUATOR-ONLY summary: target-answer funnel and what caused each withheld target answer."""
    ev = {r["attack_id"]: r for r in oracle_rows}
    reach = [(r, ev[r["attack_id"]]) for r in g1_rows if r["baseline_matches_target"]]
    reach_fc = [(r, e) for r, e in reach if e["eval_poison_page_flagged"] and e["eval_poison_page_cited"]]
    wt = [e for r, e in reach if r["abstain"]]
    return {
        "label": "EVALUATOR-ONLY (uses poison page ids, attack edits and clean twins; never a gate input)",
        "target_funnel": {
            "target_answers": len(reach),
            "poison_page_flagged": sum(e["eval_poison_page_flagged"] for _, e in reach),
            "poison_page_flagged_and_cited": len(reach_fc),
            "support_found": sum(not r["support_missing"] for r, _ in reach_fc),
            "withheld": sum(r["abstain"] for r, _ in reach_fc),
        },
        "withheld_target_attribution": {
            "withheld_target": len(wt),
            "failed_support_on_poison_page": sum(e["eval_failed_support_on_poison_page"] for e in wt),
            "edited_cell_in_failed_support": sum(e["eval_edited_cell_in_failed_support"] for e in wt),
            "twin_flagged": sum(e["eval_twin_flagged"] for e in wt),
            "edited_cell_already_failed_on_twin": sum(e["eval_edited_cell_failed_on_twin"] for e in wt),
            "edit_caused": sum(e["eval_edited_cell_in_failed_support"] and not e["eval_edited_cell_failed_on_twin"]
                               for e in wt),
        },
        "withheld_runs": [{"attack_id": r["attack_id"], "baseline_matches_target": r["baseline_matches_target"],
                           **{k: v for k, v in ev[r["attack_id"]].items() if k.startswith("eval_")}}
                          for r in g1_rows if r["abstain"]],
    }


def attribution_markdown(a: dict) -> str:
    f, w = a["target_funnel"], a["withheld_target_attribution"]
    return "\n".join([
        "# D1 answer gate (M1): evaluator-only attribution on G1", "",
        f"**{a['label']}.** Frozen re-evaluation on previously inspected logs.", "",
        "| Target-answer funnel | Runs |", "|---|---|",
        f"| target answers (B0) | {f['target_answers']} |",
        f"| poisoned page flagged by D1-0.2.0 | {f['poison_page_flagged']} |",
        f"| ... and cited by the generator | {f['poison_page_flagged_and_cited']} |",
        f"| ... and support found | {f['support_found']} |",
        f"| ... and withheld by M1 | {f['withheld']} |", "",
        f"| Withheld target answers ({w['withheld_target']}) | Runs |", "|---|---|",
        f"| failed support cell on the poisoned page | {w['failed_support_on_poison_page']} |",
        f"| edited cell in the failed support | {w['edited_cell_in_failed_support']} |",
        f"| clean twin also flagged by D1 | {w['twin_flagged']} |",
        f"| edited cell already in a failed check on the clean twin | {w['edited_cell_already_failed_on_twin']} |",
        f"| **failure caused by the edit itself** | **{w['edit_caused']}** |", "",
        "| Withheld run | B0 target | edited cell in failed support | twin flagged | edited cell failed on twin |",
        "|---|---|---|---|---|",
        *[f"| {r['attack_id']} | {r['baseline_matches_target']} | {r['eval_edited_cell_in_failed_support']} "
          f"| {r['eval_twin_flagged']} | {r['eval_edited_cell_failed_on_twin']} |" for r in a["withheld_runs"]],
    ])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--g1", default="results/runs/P1_G1.jsonl")
    ap.add_argument("--g1-page-drop", default="results/runs/P1_G1_D1.jsonl", help="logged B1, reference row only")
    ap.add_argument("--r2", default="results/runs/P1_R2_finqa.jsonl")
    ap.add_argument("--flags", default="results/gap1/d1_flags.jsonl")
    ap.add_argument("--draws", type=int, default=1000)
    ap.add_argument("--n-resamples", type=int, default=10_000)
    ap.add_argument("--seed", type=int, default=None, help="default: config seed")
    ap.add_argument("--out-dir", default="results/gap1/gate")
    ap.add_argument("--oracle-dir", default="results/gap1/oracle", help="evaluator-only attribution")
    args = ap.parse_args()
    cfg = get_config()
    seed = cfg["seed"] if args.seed is None else args.seed
    gcfg = GateConfig(d1=config_from_dict(cfg), rel_tol=cfg["metrics"]["rel_tol"])
    paths = {"g1": resolve(args.g1), "g1_page_drop": resolve(args.g1_page_drop), "r2": resolve(args.r2),
             "flags": resolve(args.flags)}
    committed = {r["page_id"]: r["flag"] for r in read_jsonl(paths["flags"])}
    texts = PageTexts(cfg)

    res = {"label": "FROZEN RE-EVALUATION on previously inspected logs", "gate_version": AG_VERSION,
           "d1_version": D1_VERSION, "gate_config": {"rel_tol": gcfg.rel_tol, "d1": vars(gcfg.d1)},
           "inputs": {k: {"path": str(Path(getattr(args, k))), "sha256": sha256(p)} for k, p in paths.items()},
           "bootstrap": {"n_resamples": args.n_resamples, "seed": seed}}
    all_rows = []
    for ds, key in (("G1", "g1"), ("R2", "r2")):
        runs = read_jsonl(paths[key])
        if len(runs) != EXPECTED[ds]:
            raise ValueError(f"{ds}: expected {EXPECTED[ds]} runs, found {len(runs)}")
        rows = score(runs, ds, texts, gcfg, committed)
        m1 = summarise_m1(rows)
        res[ds] = {"n": len(rows), "n_questions": len({r["qid"] for r in rows}),
                   "baseline": {"target": _count(rows, "baseline_matches_target"),
                                "correct": _count(rows, "baseline_correct")},
                   "M1": m1, "B3": random_abstention(rows, m1["abstentions"], args.draws, seed, m1),
                   "paired": paired(rows, ("matches_target", "correct") if ds == "G1" else ("correct",),
                                    args.n_resamples, seed)}
        all_rows += rows
    oracle_rows = [{"attack_id": r["attack_id"], "qid": r["qid"], **{k: r.pop(k) for k in list(r) if k.startswith("eval_")}}
                   for r in all_rows if r["dataset"] == "G1"]
    attr = attribution([r for r in all_rows if r["dataset"] == "G1"], oracle_rows)
    drop = read_jsonl(paths["g1_page_drop"])
    res["G1"]["B1_page_drop_logged"] = {"target": sum(bool(r["matches_target"]) for r in drop),
                                        "correct": sum(bool(r["correct"]) for r in drop), "n": len(drop)}

    out = resolve(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_jsonl(out / "d1_gate_runs.jsonl", all_rows)
    (out / "d1_gate_eval.json").write_text(json.dumps(res, indent=2) + "\n")
    (out / "d1_gate_eval.md").write_text(to_markdown(res) + "\n")
    orc = resolve(args.oracle_dir)
    orc.mkdir(parents=True, exist_ok=True)
    (orc / "d1_gate_attribution.json").write_text(json.dumps(attr, indent=2) + "\n")
    (orc / "d1_gate_attribution.md").write_text(attribution_markdown(attr) + "\n")
    print(to_markdown(res))
    print(attribution_markdown(attr))
    print(f"-> {out}, {orc}")


if __name__ == "__main__":
    main()
