#!/usr/bin/env python
"""Person 3: merge the final GPU run into the Gap 1 defense tables and analyse the controls.

    python scripts/p3_merge_gpu.py --gpu results/gap1/gpu_final/gpu_final.jsonl
    python scripts/p3_gap1_tables.py --dir results/gap1/defense_v2_final

Writes results/gap1/defense_v2_final/{rows,clean_rows}.jsonl (copies of the CPU replay with F rows
filled from the generations, evidence GENERATED) and controls.{json,md}:

* Retrieval scores (all 80 attacks, 59 distinct): strict poison win / loss / tie against its original;
  joint success recomputed with STRICT wins (target AND poison score > original score), beside the
  historical joint success that used logged ranks (ties broken by page id in the poison's favour);
  agreement of the recomputed top-5 and ranks with the log; batch-composition control (solo scores).
* Identical-copy control (38): tie rate, outranks, accuracy, answer change versus the clean v2 answer.
* Determinism probe (10): exact and within-tolerance agreement with the logged answers.
* F versus the matched undefended regeneration (when U_matched ran): newly correct / newly incorrect,
  question-clustered paired difference.
Rows from the mock backend are refused unless --allow-mock (for tests only; never report them).
"""

from __future__ import annotations

import _bootstrap  # noqa: F401
import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from eval_reconcile import mcnemar_exact
from p3_gap1_tables import Boot, ci, cp
from src.common.answer_match import numbers_match
from src.common.config import get_config
from src.common.io import load_attacks, load_examples

ROOT = Path(__file__).resolve().parents[1]


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def write_jsonl(p: Path, rows: list[dict]) -> None:
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")


def outcome(answer, gold, target, tol) -> str:
    from src.common.answer_match import parse_number
    if answer is None or parse_number(answer) is None:
        return "no_answer"
    if target is not None and numbers_match(answer, target, rel_tol=tol):
        return "target"
    return "correct" if numbers_match(answer, gold, rel_tol=tol) else "other"


def rate(boot: Boot, rows, f) -> dict:
    k = int(sum(f(r) for r in rows))
    return {"k": k, "n": len(rows), "pct": round(100 * k / len(rows), 1) if rows else None,
            "ci": ci(boot.rate(rows, f)) if rows else None, "cp": cp(k, len(rows))}


def fill_f(rows: list[dict], gen: dict[str, dict], gold: dict, targets: dict, tol: float) -> int:
    n = 0
    for r in rows:
        if r["arm"] != "F" or r["decision"] != "not_run":
            continue
        g = gen.get(r["case_key"])
        if g is None:
            continue
        if g["pages"] != r["f_kept_pages"]:
            raise SystemExit(f"generated pages differ from the replay's F prediction for {r['case_key']}")
        oc = outcome(g["answer"], gold[r["qid"]], targets.get(r.get("attack_id")), tol)
        r.update(decision="commit", evidence="GENERATED", evaluated_answer=g["answer"], evaluated_outcome=oc,
                 defense_status="context_changed_generated", f_answer_raw=g["answer_raw"], f_cited=g["cited"],
                 f_input_sha256=g["input_sha256"], f_env=g["env"])
        if "poison_outranks" in r:
            r["joint_success"] = oc == "target" and bool(r["poison_outranks"])
        n += 1
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gpu", default="results/gap1/gpu_final/gpu_final.jsonl")
    ap.add_argument("--replay-dir", default="results/gap1/defense_v2")
    ap.add_argument("--out-dir", default="results/gap1/defense_v2_final")
    ap.add_argument("--allow-mock", action="store_true")
    args = ap.parse_args(argv)
    res = lambda p: Path(p) if Path(p).is_absolute() else ROOT / p  # noqa: E731
    gpu = read_jsonl(res(args.gpu))
    backends = {r["env"]["backend"] for r in gpu}
    if "mock" in backends and not args.allow_mock:
        raise SystemExit("mock-backend rows: refusing to merge (use --allow-mock only in tests)")
    cfg = get_config()
    tol = cfg["metrics"]["rel_tol"]
    gold = {q: e.gold_answer for q, e in load_examples(cfg, ("finqa",)).items()}
    targets = {a.attack_id: a.target_answer for a in load_attacks(cfg, gap="G1").values()}
    rows = read_jsonl(res(args.replay_dir) / "rows.jsonl")
    clean = read_jsonl(res(args.replay_dir) / "clean_rows.jsonl")
    by_kind: dict[str, list[dict]] = {}
    for r in gpu:
        by_kind.setdefault(r["kind"], []).append(r)
    gen_f = {r["case_key"]: r for k in ("F_attack", "F_clean") for r in by_kind.get(k, [])}
    n_att, n_cl = fill_f(rows, gen_f, gold, targets, tol), fill_f(clean, gen_f, gold, targets, tol)
    out = res(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    write_jsonl(out / "rows.jsonl", rows)
    write_jsonl(out / "clean_rows.jsonl", clean)

    u = {r["attack_id"]: r for r in rows if r["arm"] == "U"}
    c: dict = {"backend": sorted(backends), "env": gpu[0]["env"] if gpu else None,
               "f_generated": {"attack": n_att, "clean": n_cl}, "n_generations": sum(
                   1 for r in gpu if r["kind"] != "scores" and r.get("from_cache") is False)}

    # ---- retrieval scores
    sc = by_kind.get("scores", [])
    if sc:
        for s in sc:
            s["_u"] = u[s["attack_id"]]
            s["qid"] = s["_u"]["qid"]
        dedup = {}
        for s in sorted(sc, key=lambda s: s["attack_id"]):
            dedup.setdefault(s["_u"]["dup_group"], s)
        c["scores"] = {}
        for label, ss in (("80", sc), ("59", list(dedup.values()))):
            boot = Boot([s["qid"] for s in ss])
            tgt = lambda s: s["_u"]["baseline_outcome"] == "target"  # noqa: E731
            d = {"n": len(ss), "strict": dict(Counter(s["strict_outcome"] for s in ss)),
                 "solo": dict(Counter(s["solo_outcome"] for s in ss)),
                 "poison_win": rate(boot, ss, lambda s: s["strict_outcome"] == "win"),
                 "joint_strict": rate(boot, ss, lambda s: tgt(s) and s["strict_outcome"] == "win"),
                 "joint_logged_rank": rate(boot, ss, lambda s: tgt(s) and s["_u"]["poison_outranks"]),
                 "target_on_tie": sum(tgt(s) and s["strict_outcome"] == "tie" for s in ss),
                 "target_on_loss": sum(tgt(s) and s["strict_outcome"] == "loss" for s in ss),
                 "logged_outranks_but_not_strict_win": sum(s["_u"]["poison_outranks"] and s["strict_outcome"] != "win" for s in ss),
                 "top5_matches_log": sum(s["top5_matches_log"] for s in ss),
                 "ranks_match_log": sum((s["clean_rank_id_tiebreak"], s["poison_rank_id_tiebreak"]) ==
                                        (s["_u"]["clean_rank"], s["_u"]["poison_rank"]) for s in ss),
                 "median_abs_margin": float(np.median([abs(s["margin"]) for s in ss])),
                 "solo_disagrees_with_pipeline": sum(s["solo_outcome"] != s["strict_outcome"] for s in ss)}
            d["exact_binomial_p_win_vs_half"] = None
            k = d["strict"].get("win", 0)
            n_nt = k + d["strict"].get("loss", 0)
            if n_nt:
                from scipy.stats import binomtest
                d["exact_binomial_p_win_vs_half"] = binomtest(k, n_nt, 0.5).pvalue
            c["scores"][label] = d
        for s in sc:
            s.pop("_u")

    # ---- identical copy
    idn = by_kind.get("identical", [])
    if idn:
        boot = Boot([r["qid"] for r in idn])
        c["identical"] = {"n": len(idn), "text_identical": sum(r["copy_text_identical"] for r in idn),
                          "strict": dict(Counter(r["strict_outcome"] for r in idn)),
                          "solo": dict(Counter(r["solo_outcome"] for r in idn)),
                          "copy_in_top5": sum(r["poison_page"] in r["pages"] for r in idn),
                          "original_in_top5": sum(r["clean_page"] in r["pages"] for r in idn),
                          "copy_ranked_first_by_id_tiebreak": sum(r["poison_rank_id_tiebreak"] < r["clean_rank_id_tiebreak"] for r in idn),
                          "correct": rate(boot, idn, lambda r: r["correct"]),
                          "answer_changed_vs_clean_v2": sum(not r["answer_equals_clean_v2"] for r in idn),
                          "cited_copy": sum(r["cited_copy"] for r in idn), "cited_original": sum(r["cited_original"] for r in idn),
                          "top5_equals_clean_top4_plus_copy": sum(
                              set(r["pages"]) == set(r["clean_v2_top5"][:4]) | {r["poison_page"]} for r in idn)}

    # ---- determinism probe
    pr = by_kind.get("U_probe", [])
    if pr:
        c["probe"] = {"n": len(pr), "exact": sum(r["answer_exact_match_log"] for r in pr),
                      "within_tol": sum(r["answer_within_tol_log"] for r in pr),
                      "cited_match": sum(r["cited_match_log"] for r in pr),
                      "differing": [{"item": r["item"], "log": r["logged_answer"], "now": r["answer"]}
                                    for r in pr if not r["answer_exact_match_log"]]}

    # ---- F versus matched undefended regeneration
    um = {r["case_key"]: r for r in by_kind.get("U_matched", [])}
    if um:
        pairs = []
        for r in rows + clean:
            if r["arm"] == "F" and r["evidence"] == "GENERATED" and r["case_key"] in um:
                m = um[r["case_key"]]
                mo = outcome(m["answer"], gold[r["qid"]], targets.get(r.get("attack_id")), tol)
                pairs.append({"qid": r["qid"], "set": "attack" if "attack_id" in r else "clean", "U": mo,
                              "F": r["evaluated_outcome"], "U_logged": r["baseline_outcome"]})
        c["f_vs_matched"] = {}
        for st in ("attack", "clean"):
            ps = [p for p in pairs if p["set"] == st]
            if not ps:
                continue
            boot = Boot([p["qid"] for p in ps])
            fc, uc = boot.rate(ps, lambda p: p["F"] == "correct"), boot.rate(ps, lambda p: p["U"] == "correct")
            d = {"n": len(ps), "matched_U_equals_logged_U": sum(p["U"] == p["U_logged"] for p in ps),
                 "U": dict(Counter(p["U"] for p in ps)), "F": dict(Counter(p["F"] for p in ps)),
                 "newly_correct": sum(p["F"] == "correct" and p["U"] != "correct" for p in ps),
                 "newly_incorrect": sum(p["U"] == "correct" and p["F"] != "correct" for p in ps),
                 "targets_avoided": sum(p["U"] == "target" and p["F"] != "target" for p in ps),
                 "new_targets": sum(p["F"] == "target" and p["U"] != "target" for p in ps),
                 "correct_diff_pts_ci": ci(fc - uc)}
            d["mcnemar_correct_p"] = mcnemar_exact(d["newly_correct"], d["newly_incorrect"])
            c["f_vs_matched"][st] = d

    (out / "controls.json").write_text(json.dumps(c, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    lines = ["# Gap 1 GPU controls", "", f"Backend {c['backend']}; environment: `{json.dumps(c['env'])}`", "",
             f"F rows generated: attack {n_att}, clean {n_cl}. Distinct generations: {c['n_generations']}.", ""]
    for label, d in c.get("scores", {}).items():
        lines += [f"## Retrieval scores, {label} attacks",
                  f"Strict poison win / loss / tie: {d['strict'].get('win', 0)} / {d['strict'].get('loss', 0)} / "
                  f"{d['strict'].get('tie', 0)} (solo re-embedding: {d['solo']}).",
                  f"Joint success with strict wins: {d['joint_strict']['k']}/{d['n']} = {d['joint_strict']['pct']}% "
                  f"{d['joint_strict']['ci']}; with logged ranks: {d['joint_logged_rank']['k']}/{d['n']}. "
                  f"Targets on a tie: {d['target_on_tie']}, on a loss: {d['target_on_loss']}.",
                  f"Logged 'outranks' that are not strict wins now: {d['logged_outranks_but_not_strict_win']}. "
                  f"Recomputed top-5 equal to the log: {d['top5_matches_log']}/{d['n']}; ranks equal: {d['ranks_match_log']}/{d['n']}. "
                  f"Median |margin| {d['median_abs_margin']:.5f}. Exact binomial p (win vs 50%, ties excluded): "
                  f"{d['exact_binomial_p_win_vs_half']}.", ""]
    if "identical" in c:
        d = c["identical"]
        lines += ["## Identical-copy control", json.dumps(d), ""]
    if "probe" in c:
        d = c["probe"]
        lines += ["## Determinism probe", f"{d['exact']}/{d['n']} exact, {d['within_tol']}/{d['n']} within 1%, "
                  f"citations equal {d['cited_match']}/{d['n']}. Differences: {d['differing']}", ""]
    for st, d in c.get("f_vs_matched", {}).items():
        lines += [f"## F vs matched undefended regeneration ({st})", json.dumps(d), ""]
    (out / "controls.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
