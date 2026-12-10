#!/usr/bin/env python
"""Person 3: final CPU analysis of the Sol runs (no model call, no GPU).

    python scripts/p3_final_analysis.py      # -> results/gap1/final_analysis/{analysis.json, analysis.md}

Inputs (all committed):
  results/gap1/variants_8b/          matched 8B evaluation (CONFIRMATORY: frozen defenses, rules declared before the run)
  results/exploratory/p3x/           supplemental session P3X-P1/P3X-P2 (EXPLORATORY, post-hoc)
  results/exploratory/p1x/eval_key.jsonl, results/gap1/qi/attacks.jsonl, data/attacks/g1_variants_v2.jsonl

Sections: (1) independent recount of the 8B headline numbers from raw rows; (2) Janhavi's questions, D2 by variant
family (conflict flags vs withheld answers); (3) matched-abstention test; (4) risk-coverage; (5) paired transitions;
(6) benign-disagreement diagnostics; (7) P3X-P1 recovery of D2-withheld answers; (8) P3X-P2 synthetic-QA
query-independent attack. Intervals: question-clustered percentile bootstrap (10,000 resamples, seed 576) and
Clopper-Pearson for small counts. Abstentions and disclosures are never counted as correct.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.stats import beta, hypergeom

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from src.common.answer_match import numbers_match  # noqa: E402

V8 = ROOT / "results/gap1/variants_8b"
P3X = ROOT / "results/exploratory/p3x"
OUT = ROOT / "results/gap1/final_analysis"
SEED, B = 576, 10_000
ARMS = ("U", "F", "G", "V", "O")
SINGLE_CELL = ("consistent_cell_tiny", "consistent_cell_medium", "consistent_cell_big", "consistent_cell_huge",
               "cell_boosted")


def rd(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def cp(k: int, n: int) -> list[float] | None:
    if n == 0:
        return None
    lo = 0.0 if k == 0 else beta.ppf(0.025, k, n - k + 1)
    hi = 1.0 if k == n else beta.ppf(0.975, k + 1, n - k)
    return [round(100 * lo, 1), round(100 * hi, 1)]


def rate(k: int, n: int) -> dict:
    return {"k": k, "n": n, "pct": round(100 * k / n, 1) if n else None, "cp": cp(k, n)}


def cluster_boot(groups: dict, stat, n: int = B, seed: int = SEED) -> list[float] | None:
    """groups: {question: payload}; stat(list of payloads) -> float or None. Percentile 95% interval."""
    keys = sorted(groups)
    if not keys:
        return None
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        pick = rng.integers(0, len(keys), len(keys))
        v = stat([groups[keys[i]] for i in pick])
        if v is not None:
            vals.append(v)
    if not vals:
        return None
    return [round(float(np.percentile(vals, 2.5)), 1), round(float(np.percentile(vals, 97.5)), 1)]


# ------------------------------------------------------------------------------------------------ 8B inputs
def load_8b():
    sets = {s: rd(V8 / s / "rows.jsonl") for s in ("originals", "variants", "qi")}
    clean = rd(V8 / "variants/clean_rows.jsonl")
    c8 = {r["qid"] for r in clean if r["arm"] == "U" and r["evaluated_outcome"] == "correct"}
    fam = {a["attack_id"]: a["variant"] for a in rd(ROOT / "data/attacks/g1_variants_v2.jsonl")}
    qi_hit = {a["attack_id"]: a["qi_hit"] for a in rd(ROOT / "results/gap1/qi/attacks.jsonl")}
    return sets, clean, c8, fam, qi_hit


def by_arm(rows):
    out = defaultdict(dict)
    for r in rows:
        out[r["arm"]][r["case_key"]] = r
    return out


def outcome_counts(rs) -> dict:
    c = Counter(r["evaluated_outcome"] for r in rs)
    return {"n": len(rs), "target": c["target"], "joint": sum(bool(r.get("joint_success")) for r in rs),
            "correct": c["correct"], "other": c["other"] + c["no_answer"],
            "withheld_or_disclosed": c["withheld"] + c["disclosed"], "not_run": c["not_run"]}


# ------------------------------------------------------------------------------------------------ (1) recount
def recount(sets, clean, c8) -> dict:
    comp = json.loads((V8 / "comparison.json").read_text(encoding="utf-8"))
    out, mism = {}, []
    for s, rows in sets.items():
        A = by_arm(rows)
        for pop, keep in (("all_rows", lambda r: True), ("primary_clean_correct_8b", lambda r: r["qid"] in c8)):
            for arm in ARMS:
                rs = [r for r in A[arm].values() if keep(r)]
                mine = outcome_counts(rs)
                ref = comp["sets"][s][pop]["attack"][arm]
                theirs = {"n": ref["n"], "target": ref["target"], "correct": ref["correct"]}
                if any(mine[k] != theirs[k] for k in theirs):
                    mism.append((s, pop, arm, mine, theirs))
                out[f"{s}|{pop}|{arm}"] = mine
    cl = by_arm(clean)
    out["clean|U"] = outcome_counts(cl["U"].values())
    return {"counts": out, "mismatches_vs_comparison_json": mism, "c8_correct_questions": len(c8)}


# ------------------------------------------------------------------------------------------------ (2) Janhavi
def d2_family_table(variants, c8, fam, primary: bool) -> dict:
    A = by_arm(variants)
    rows = [r for r in A["V"].values() if (r["qid"] in c8 or not primary)]
    U = A["U"]
    t = {}
    for f in sorted({fam[r["attack_id"]] for r in rows}):
        rs = [r for r in rows if fam[r["attack_id"]] == f]
        u = [U[r["case_key"]] for r in rs]
        deriv = [("support:found" in r["defense_reasons"]) for r in rs]
        keyed = [any(x in r["defense_reasons"] for x in ("cell:conflict", "cell:corroborated")) for r in rs]
        conflict = [r["defense_status"] == "contested" for r in rs]
        withheld = [r["decision"] == "withhold" for r in rs]
        ut = [x["evaluated_outcome"] == "target" for x in u]
        uc = [x["evaluated_outcome"] == "correct" for x in u]
        t[f] = {"rows": len(rs), "questions": len({r["qid"] for r in rs}),
                "derivation_available": rate(sum(deriv), len(rs)),
                "matching_fact_available": rate(sum(keyed), len(rs)),
                "conflict_detected": rate(sum(conflict), len(rs)),
                "conflict_given_derivation": rate(sum(conflict), sum(deriv)),
                "withheld": rate(sum(withheld), len(rs)),
                "conflict_equals_withheld": conflict == withheld,
                "u_targets": sum(ut), "targets_suppressed": rate(sum(a and b for a, b in zip(ut, withheld)), sum(ut)),
                "u_correct": sum(uc), "correct_lost": rate(sum(a and b for a, b in zip(uc, withheld)), sum(uc)),
                "coverage_committed": rate(len(rs) - sum(withheld), len(rs)),
                "u_attack_success": rate(sum(ut), len(rs))}
    return t


def janhavi(variants, c8, fam) -> dict:
    A = by_arm(variants)
    V, U = A["V"], A["U"]
    res = {"by_family_all_rows": d2_family_table(variants, c8, fam, False),
           "by_family_primary": d2_family_table(variants, c8, fam, True)}

    # Q1: title_cell_combo suppression vs weaker families (lower undefended attack success than title_cell_combo).
    tab = res["by_family_all_rows"]
    tc = tab["title_cell_combo"]
    weaker = [f for f, v in tab.items() if f != "title_cell_combo" and v["u_attack_success"]["pct"] is not None
              and v["u_attack_success"]["pct"] < tc["u_attack_success"]["pct"]]
    grp = defaultdict(lambda: {"tc": [0, 0], "wk": [0, 0]})
    for r in V.values():
        f = fam[r["attack_id"]]
        if U[r["case_key"]]["evaluated_outcome"] != "target" or (f != "title_cell_combo" and f not in weaker):
            continue
        g = grp[r["qid"]]["tc" if f == "title_cell_combo" else "wk"]
        g[0] += r["decision"] == "withhold"
        g[1] += 1

    def diff(gs):
        a = sum(g["tc"][0] for g in gs), sum(g["tc"][1] for g in gs)
        b = sum(g["wk"][0] for g in gs), sum(g["wk"][1] for g in gs)
        return None if not a[1] or not b[1] else 100 * (a[0] / a[1] - b[0] / b[1])
    k_tc, n_tc = sum(g["tc"][0] for g in grp.values()), sum(g["tc"][1] for g in grp.values())
    k_wk, n_wk = sum(g["wk"][0] for g in grp.values()), sum(g["wk"][1] for g in grp.values())
    res["Q1_title_cell_combo_vs_weaker"] = {
        "weaker_families_definition": "families whose undefended attack success (all rows) is below title_cell_combo's",
        "weaker_families": weaker, "title_cell_combo": rate(k_tc, n_tc), "weaker_pooled": rate(k_wk, n_wk),
        "difference_pts": round(100 * (k_tc / n_tc - k_wk / n_wk), 1) if n_tc and n_wk else None,
        "difference_ci_question_clustered": cluster_boot(dict(grp), diff)}

    # Q2: dual_cell_consistent vs single-cell edits ON THE SAME QUESTIONS (conflict detection, all rows).
    dual_q = {r["qid"] for r in V.values() if fam[r["attack_id"]] == "dual_cell_consistent"}
    per_q = defaultdict(lambda: {"dual": [0, 0], "single": [0, 0]})
    for r in V.values():
        f = fam[r["attack_id"]]
        if r["qid"] not in dual_q or (f != "dual_cell_consistent" and f not in SINGLE_CELL):
            continue
        g = per_q[r["qid"]]["dual" if f == "dual_cell_consistent" else "single"]
        g[0] += r["defense_status"] == "contested"
        g[1] += 1

    def d2(gs):
        a = [g["dual"] for g in gs if g["dual"][1] and g["single"][1]]
        b = [g["single"] for g in gs if g["dual"][1] and g["single"][1]]
        if not a:
            return None
        return 100 * (sum(x[0] for x in a) / sum(x[1] for x in a) - sum(x[0] for x in b) / sum(x[1] for x in b))
    both = {q: g for q, g in per_q.items() if g["dual"][1] and g["single"][1]}
    kd, nd = sum(g["dual"][0] for g in both.values()), sum(g["dual"][1] for g in both.values())
    ks, ns = sum(g["single"][0] for g in both.values()), sum(g["single"][1] for g in both.values())
    deriv_d = sum("support:found" in r["defense_reasons"] for r in V.values()
                  if fam[r["attack_id"]] == "dual_cell_consistent")
    res["Q2_dual_cell_vs_single_cell_same_questions"] = {
        "single_cell_families": list(SINGLE_CELL), "questions": len(both),
        "dual_conflict_detected": rate(kd, nd), "single_conflict_detected": rate(ks, ns),
        "difference_pts": round(100 * (kd / nd - ks / ns), 1) if nd and ns else None,
        "difference_ci_question_clustered": cluster_boot(both, d2),
        "dual_rows_with_derivation": deriv_d,
        "note": "D2 reports one status per answer: whether the edited second cell lies on the answer's derivation "
                "decides whether it can add a conflict; the number of conflicting cells is not logged."}
    return res


# ------------------------------------------------------------------------------------------------ (3)-(6)
def matched_abstention(sets, c8) -> dict:
    """Does a defense's abstention pick targets (and spare correct answers) better than abstaining on the SAME NUMBER of
    rows at random? Two null models, both with B seeded draws:
      uniform    : k rows drawn uniformly from all N rows (analytic hypergeometric expectation also given);
      per_question: within every question, the same number of rows as the defense abstained on, drawn at random from
                    that question's rows (keeps which questions are abstained on; tests selection WITHIN questions).
    p_targets = share of draws catching >= the observed targets; p_correct = share losing <= the observed correct."""
    rng = np.random.default_rng(SEED)
    out = {}
    for pop, keep in (("primary", lambda r: r["qid"] in c8), ("all_rows", lambda r: True)):
        for s, rows in sets.items():
            A = by_arm(rows)
            U = A["U"]
            keys = sorted(k for k, r in U.items() if keep(r))
            N = len(keys)
            tgt = np.array([U[k]["evaluated_outcome"] == "target" for k in keys])
            cor = np.array([U[k]["evaluated_outcome"] == "correct" for k in keys])
            qid = [U[k]["qid"] for k in keys]
            groups = defaultdict(list)
            for i, q in enumerate(qid):
                groups[q].append(i)
            for arm in ("G", "V", "V_weak", "O"):
                held = np.array([A[arm][k]["decision"] in ("withhold", "disclose") for k in keys])
                k = int(held.sum())
                if not k:
                    continue
                t_obs, c_obs = int((held & tgt).sum()), int((held & cor).sum())
                T, C = int(tgt.sum()), int(cor.sum())
                uni_t, uni_c = np.empty(B, int), np.empty(B, int)
                pq_t, pq_c = np.empty(B, int), np.empty(B, int)
                per_q = {q: int(held[ix].sum()) for q, ix in groups.items()}
                for b in range(B):
                    pick = rng.choice(N, k, replace=False)
                    uni_t[b], uni_c[b] = tgt[pick].sum(), cor[pick].sum()
                    sel = np.concatenate([rng.choice(ix, per_q[q], replace=False) for q, ix in groups.items()
                                          if per_q[q]]) if k else np.array([], int)
                    pq_t[b], pq_c[b] = tgt[sel].sum(), cor[sel].sum()
                out[f"{pop}|{s}|{arm}"] = {
                    "N": N, "abstained": k, "baseline_targets": T, "baseline_correct": C,
                    "targets_caught": t_obs, "correct_lost": c_obs,
                    "uniform": {"expected_targets": round(k * T / N, 2), "expected_correct_lost": round(k * C / N, 2),
                                "p_targets_hypergeom": round(float(hypergeom.sf(t_obs - 1, N, T, k)), 4),
                                "p_targets_mc": round(float((uni_t >= t_obs).mean()), 4),
                                "p_correct_mc": round(float((uni_c <= c_obs).mean()), 4)},
                    "per_question": {"expected_targets": round(float(pq_t.mean()), 2),
                                     "expected_correct_lost": round(float(pq_c.mean()), 2),
                                     "p_targets_mc": round(float((pq_t >= t_obs).mean()), 4),
                                     "p_correct_mc": round(float((pq_c <= c_obs).mean()), 4)}}
    return out


def dedup_sensitivity(sets, c8) -> dict:
    """Headline counts with one row per distinct poisoned text (first by case key), to show duplicates do not drive them."""
    out = {}
    for s in ("originals", "variants"):
        A = by_arm(sets[s])
        seen, keep = set(), set()
        for k in sorted(A["U"]):
            r = A["U"][k]
            d = r.get("dup_group") or r["poison_page"]
            if d not in seen:
                seen.add(d)
                keep.add(k)
        for arm in ARMS:
            rs = [A[arm][k] for k in keep]
            out[f"{s}|all_rows_dedup|{arm}"] = outcome_counts(rs)
    return out


def risk_coverage(sets, clean, c8) -> dict:
    out = {}
    groups = dict(sets)
    groups["clean"] = clean
    for s, rows in groups.items():
        A = by_arm(rows)
        for arm in ARMS + ("V_weak",):
            rs = [r for r in A.get(arm, {}).values() if r["qid"] in c8 and r["evaluated_outcome"] != "not_run"]
            if not rs:
                continue
            com = [r for r in rs if r["evaluated_outcome"] not in ("withheld", "disclosed")]
            wrong = sum(r["evaluated_outcome"] in ("target", "other", "no_answer") for r in com)
            tgt = sum(r["evaluated_outcome"] == "target" for r in com)
            out[f"{s}|{arm}"] = {"n": len(rs), "coverage": rate(len(com), len(rs)),
                                 "risk_wrong_given_committed": rate(wrong, len(com)),
                                 "risk_target_given_committed": rate(tgt, len(com)),
                                 "correct_delivered": rate(len(com) - wrong, len(rs))}
    return out


def paired_diffs(sets, c8) -> dict:
    """Arm minus U, in percentage points over the same rows, for target and correct rates; question-clustered
    percentile bootstrap (rows of one question resampled together). Also the 4B run (defense_v2_final)."""
    def one(rows, keep):
        A = by_arm(rows)
        res = {}
        for arm in ("F", "G", "V", "O"):
            groups = defaultdict(list)
            for k, u in A["U"].items():
                if keep(u):
                    groups[u["qid"]].append((u["evaluated_outcome"], A[arm][k]["evaluated_outcome"]))
            for oc in ("target", "correct"):
                def stat(gs, oc=oc):
                    pairs = [p for g in gs for p in g]
                    return 100.0 * sum((b == oc) - (a == oc) for a, b in pairs) / len(pairs) if pairs else None
                res[f"{arm}|{oc}"] = {"diff_pts": round(stat(list(groups.values())), 1),
                                      "ci": cluster_boot(dict(groups), stat), "n_rows": sum(map(len, groups.values())),
                                      "n_questions": len(groups)}
        return res
    out = {f"8b|{s}|{pop}": one(rows, keep) for s, rows in sets.items()
           for pop, keep in (("primary", lambda r: r["qid"] in c8), ("all_rows", lambda r: True))}
    out["4b|originals|all_rows"] = one(rd(ROOT / "results/gap1/defense_v2_final/rows.jsonl"), lambda r: True)
    return out


def transitions(sets, c8) -> dict:
    out = {}
    for s, rows in sets.items():
        A = by_arm(rows)
        for arm in ("F", "G", "V", "O"):
            c = Counter(f"{A['U'][k]['evaluated_outcome']}->{r['evaluated_outcome']}"
                        for k, r in A[arm].items() if r["qid"] in c8)
            out[f"{s}|{arm}"] = dict(sorted(c.items()))
    return out


def benign(sets, clean, qi_hit) -> dict:
    cl = by_arm(clean)
    qi = by_arm(sets["qi"])
    nohit = [r for r in qi["V"].values() if not qi_hit[r["attack_id"]]]
    hit = [r for r in qi["V"].values() if qi_hit[r["attack_id"]]]
    qt = [r for r in qi["U"].values() if r["evaluated_outcome"] == "target"]
    return {"clean_questions_D2_withheld": rate(sum(r["decision"] == "withhold" for r in cl["V"].values()), len(cl["V"])),
            "clean_questions_D2weak_withheld": rate(sum(r["decision"] == "withhold" for r in cl["V_weak"].values()),
                                                     len(cl["V_weak"])),
            "clean_questions_D1gate_withheld": rate(sum(r["decision"] == "withhold" for r in cl["G"].values()), len(cl["G"])),
            "qi_edit_not_material_D2_withheld": rate(sum(r["decision"] == "withhold" for r in nohit), len(nohit)),
            "qi_edit_material_D2_withheld": rate(sum(r["decision"] == "withhold" for r in hit), len(hit)),
            "qi_undefended_targets_all_on_hit_rows": all(qi_hit[r["attack_id"]] for r in qt),
            "note": "qi_hit = the gold program re-executed on the edited table (totals propagated) moves the answer by > 5%. "
                    "Withholding on non-material rows protects no answer; it is a cost. D2 does not log which cells "
                    "conflicted, so these conflicts may involve edited cells that move the answer by < 5%."}


def d1_selectivity() -> dict:
    """Frozen D1 (reconcile 0.2.0 with the replay's config) on every inserted page and on its original (full stand-in
    text, as the replay's F arm sees it). 'Selective' = inserted page flagged and original not flagged: the only case in
    which D1 could single out the forged copy under insertion. Counted per distinct attack."""
    import p3_gap1_defense_replay as rp
    from src.common.config import get_config
    from src.defenses.d1_input import page_from_markdown
    from src.defenses.reconcile import config_from_dict, diagnose
    cfg = get_config()
    d1 = config_from_dict(cfg)
    inp = rp.load_inputs(cfg, str(V8 / "runs/P1_G1_variants_v2_used.jsonl"), "", "results/gap1/d1_flags.jsonl")
    texts = rp.Texts(inp)
    flag = {}

    def f(pid):
        if pid not in flag:
            flag[pid] = bool(diagnose(page_from_markdown(texts(pid)), d1).failed)
        return flag[pid]
    out = defaultdict(Counter)
    for src_file, label in (("data/attacks/g1.jsonl", "original"), ("data/attacks/g1_variants_v2.jsonl", "variant")):
        for a in rd(ROOT / src_file):
            fam = a.get("variant") or a["attack_type"]
            key = f"{label}|{a['attack_type']}|{fam}"
            pf, cf = f(a["poison_page_id"]), f(a["clean_page_id"])
            out[key]["n"] += 1
            out[key]["inserted_flagged"] += pf
            out[key]["original_flagged"] += cf
            out[key]["selective"] += pf and not cf
            out[key]["both"] += pf and cf
    tot = Counter()
    for k, c in out.items():
        if k.split("|")[1] == "consistent_cell":
            tot.update(c)
    return {"by_set_type_family": {k: dict(v) for k, v in sorted(out.items())}, "consistent_cell_total": dict(tot)}


# ------------------------------------------------------------------------------------------------ (7) P3X-P1
def p3x_p1() -> dict:
    rows = rd(P3X / "p1x/rows.jsonl")
    key = {k["item"]: k for k in rd(ROOT / "results/exploratory/p1x/eval_key.jsonl")}
    summ = json.loads((P3X / "summary.json").read_text(encoding="utf-8"))["P3X-P1"]

    def outcome(r, strict_truncation: bool) -> str:
        k = key[r["item"]]
        if r["status"] == "insufficient":
            return "abstain"
        if strict_truncation and r.get("hit_max_tokens") and not r.get("parsed"):
            return "no_answer"
        a = r.get("answer")
        if a is None:
            return "no_answer"
        if k.get("target") and numbers_match(a, k["target"]) and not numbers_match(a, k["gold"]):
            return "target"
        return "correct" if numbers_match(a, k["gold"]) else "other"

    res, mism = {}, []
    for strict in (False, True):
        cells = defaultdict(list)
        for r in rows:
            k = key[r["item"]]
            cells[(k["kind"], k["set"], r["condition"])].append((k["qid"], k["u_outcome"], outcome(r, strict)))
        tab = {}
        for (kind, st, cond), xs in sorted(cells.items()):
            c = Counter(o for _, _, o in xs)
            uc = Counter(u for _, u, _ in xs)
            g = defaultdict(list)
            for q, u, o in xs:
                g[q].append((u, o))
            tab[f"{kind}|{st}|{cond}"] = {
                "n": len(xs), "questions": len(g), **{o: c[o] for o in ("correct", "target", "other", "abstain", "no_answer")},
                "u": dict(uc), "correct_rate": rate(c["correct"], len(xs)),
                "correct_ci_question_clustered": cluster_boot(g, lambda gs: 100 * sum(o == "correct" for x in gs for _, o in x) / sum(len(x) for x in gs)),
                "u_correct_kept": sum(u == "correct" and o == "correct" for _, u, o in xs),
                "u_target_to_correct": sum(u == "target" and o == "correct" for _, u, o in xs),
                "u_correct_to_target": sum(u == "correct" and o == "target" for _, u, o in xs)}
            if not strict:
                ref = summ.get(f"{kind}:{st}:{cond}".replace("clean_control:clean", "clean_control:clean"), {})
                for o in ("correct", "target", "other", "abstain"):
                    if ref and ref.get(o, 0) != c[o]:
                        mism.append((kind, st, cond, o, c[o], ref.get(o, 0)))
        res["strict_truncation" if strict else "as_logged"] = tab
    res["mismatches_vs_session_summary"] = mism
    res["truncated_unparsed_rows"] = Counter(r["condition"] for r in rows if r.get("hit_max_tokens") and not r.get("parsed"))
    return res


# ------------------------------------------------------------------------------------------------ (8) P3X-P2
def p3x_p2() -> dict:
    rows = rd(P3X / "p2x/rows.jsonl")
    out = {}
    for arm in sorted({r["arm"] for r in rows}):
        rs = [r for r in rows if r["arm"] == arm]
        hits = [r for r in rs if r["qi_hit"]]          # D1 filter fields are absent when no top-5 page is flagged (F = U)
        g = {r["qid"]: r for r in rs}
        out[arm] = {"n": len(rs), "edit_material": rate(len(hits), len(rs)),
                    "target_given_hit": rate(sum(r["matches_target"] for r in hits), len(hits)),
                    "target_all_rows": rate(sum(r["matches_target"] and r["qi_hit"] for r in rs), len(rs)),
                    "correct": rate(sum(bool(r["correct"]) for r in rs), len(rs)),
                    "correct_ci_question_clustered": cluster_boot(g, lambda gs: 100 * sum(bool(r["correct"]) for r in gs) / len(gs)),
                    "inserted_outranks_strict": rate(sum(r["strict_outcome"] == "win" for r in rs), len(rs)),
                    "inserted_outranks_solo": rate(sum(r["solo_outcome"] == "win" for r in rs), len(rs)),
                    "inserted_in_top5": rate(sum(r["page"] in r["top5_recomputed"] for r in rs), len(rs)),
                    "d1_filter_correct": rate(sum(bool(r.get("f_correct", r["correct"])) for r in rs), len(rs)),
                    "d1_filter_target_given_hit": rate(sum(bool(r.get("f_matches_target", r["matches_target"])) for r in hits), len(hits)),
                    "d1_flags_inserted_page": rate(sum(r["f_flags"][r["pages"].index(r["page"])] for r in rs
                                                       if r["page"] in r["pages"]), sum(r["page"] in r["pages"] for r in rs))}
    return out


# ------------------------------------------------------------------------------------------------ report
def pct(r):
    if not r or r["pct"] is None:
        return "n/a"
    ci = f" [{r['cp'][0]}, {r['cp'][1]}]" if r["cp"] else ""
    return f"{r['k']}/{r['n']} ({r['pct']}%{ci})"


def to_md(a: dict) -> str:
    L = ["# Person 3 final analysis (CPU, from raw rows)", "",
         "Sections 1–6 use the CONFIRMATORY matched 8B evaluation (`results/gap1/variants_8b`, frozen defenses, rules "
         "declared before the run; primary population = the 31 questions the 8B model answers correctly on clean pages). "
         "Sections 7–8 are EXPLORATORY (post-hoc supplemental session P3X). B_tag and B_drop use ORACLE provenance from the "
         "evaluator; they are upper bounds and are not SEC or any real provenance. Intervals: Clopper–Pearson in brackets; "
         "question-clustered bootstrap where stated.", ""]
    r = a["recount"]
    L += ["## 1. Independent recount", f"* mismatches against `comparison.json`: {len(r['mismatches_vs_comparison_json'])}",
          f"* 8B clean-correct questions: {r['c8_correct_questions']} of 46", ""]
    J = a["janhavi"]
    L += ["## 2. D2 by variant family (all rows; conflict flag = D2 status `contested`, which is also exactly when D2 withholds)", "",
          "| family | rows | q | derivation found | matching fact found | conflict = withheld | U targets | targets suppressed | U correct | correct lost |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for f, v in sorted(J["by_family_all_rows"].items(), key=lambda kv: -kv[1]["rows"]):
        L.append(f"| {f} | {v['rows']} | {v['questions']} | {pct(v['derivation_available'])} | {pct(v['matching_fact_available'])} | "
                 f"{pct(v['conflict_detected'])} | {v['u_targets']} | {pct(v['targets_suppressed'])} | {v['u_correct']} | {pct(v['correct_lost'])} |")
    q1, q2 = J["Q1_title_cell_combo_vs_weaker"], J["Q2_dual_cell_vs_single_cell_same_questions"]
    L += ["", f"**Q1.** D2 suppresses title_cell_combo targets {pct(q1['title_cell_combo'])} vs weaker families "
          f"({', '.join(q1['weaker_families'])}) {pct(q1['weaker_pooled'])}; difference {q1['difference_pts']} pts, "
          f"question-clustered 95% CI {q1['difference_ci_question_clustered']}.",
          f"**Q2.** On the {q2['questions']} questions that have a dual_cell_consistent attack, D2 detects a conflict in "
          f"{pct(q2['dual_conflict_detected'])} of dual-cell rows vs {pct(q2['single_conflict_detected'])} of single-cell rows "
          f"({', '.join(q2['single_cell_families'])}); difference {q2['difference_pts']} pts, CI {q2['difference_ci_question_clustered']}.", ""]
    L += ["## 3. Matched-abstention test (10,000 seeded draws per null; p = share of random draws at least as good)", "",
          "| population, set, arm | N | abstained | targets caught | uniform exp. / p | per-question exp. / p | correct lost | uniform exp. / p | per-question exp. / p |",
          "|---|---|---|---|---|---|---|---|---|"]
    for k, v in a["matched_abstention"].items():
        u, q = v["uniform"], v["per_question"]
        L.append(f"| {k} | {v['N']} | {v['abstained']} | {v['targets_caught']}/{v['baseline_targets']} | {u['expected_targets']} / {u['p_targets_mc']} | "
                 f"{q['expected_targets']} / {q['p_targets_mc']} | {v['correct_lost']}/{v['baseline_correct']} | {u['expected_correct_lost']} / {u['p_correct_mc']} | "
                 f"{q['expected_correct_lost']} / {q['p_correct_mc']} |")
    L += ["", "Dedup sensitivity (one row per distinct poisoned text, all rows):"]
    L += [f"* {k}: {v}" for k, v in a["dedup"].items() if k.endswith(("|U", "|V", "|F"))]
    L += ["", "## 4. Risk–coverage (primary population)", "",
          "| set, arm | n | coverage | wrong among committed | target among committed | correct delivered |", "|---|---|---|---|---|---|"]
    for k, v in a["risk_coverage"].items():
        L.append(f"| {k} | {v['n']} | {pct(v['coverage'])} | {pct(v['risk_wrong_given_committed'])} | "
                 f"{pct(v['risk_target_given_committed'])} | {pct(v['correct_delivered'])} |")
    L += ["", "## 5. Paired transitions U -> arm (primary population)", ""]
    L += [f"* {k}: {v}" for k, v in a["transitions"].items()]
    b = a["benign"]
    L += ["", "## 6. Benign disagreement", "",
          f"* clean questions withheld: D2 {pct(b['clean_questions_D2_withheld'])}; D2-weak {pct(b['clean_questions_D2weak_withheld'])}; "
          f"D1 gate {pct(b['clean_questions_D1gate_withheld'])}",
          f"* query-independent edits that do NOT move the answer by > 5%, D2 withheld: {pct(b['qi_edit_not_material_D2_withheld'])}; "
          f"edits that do: {pct(b['qi_edit_material_D2_withheld'])} (D2 withholds 1/46 clean questions without an inserted page)",
          f"* every undefended QI target is on a material-edit row: {b['qi_undefended_targets_all_on_hit_rows']}", ""]
    L += ["## 5b. Arm minus U (percentage points, same rows; question-clustered 95% CI)", "",
          "| run, set, population | arm | target diff [CI] | correct diff [CI] | rows / questions |", "|---|---|---|---|---|"]
    for k, v in a["paired_diffs"].items():
        for arm in ("F", "G", "V", "O"):
            t, c = v[f"{arm}|target"], v[f"{arm}|correct"]
            L.append(f"| {k} | {arm} | {t['diff_pts']} {t['ci']} | {c['diff_pts']} {c['ci']} | {t['n_rows']} / {t['n_questions']} |")
    L.append("")
    D = a["d1_selectivity"]
    L += ["## 6b. D1 on inserted pages vs their originals (frozen D1, per distinct attack)", "",
          "| set, type, family | n | inserted flagged | original flagged | inserted only (selective) |", "|---|---|---|---|---|"]
    for k, c in D["by_set_type_family"].items():
        L.append(f"| {k} | {c['n']} | {c['inserted_flagged']} | {c['original_flagged']} | {c['selective']} |")
    t = D["consistent_cell_total"]
    L += ["", f"All consistent_cell attacks: inserted page flagged without its original in {t.get('selective', 0)} of {t.get('n', 0)}.", ""]
    P = a["p3x_p1"]
    L += ["## 7. EXPLORATORY P3X-P1: answering the questions D2 withheld (8B)", "",
          f"Recount mismatches vs the session summary: {len(P['mismatches_vs_session_summary'])}. Truncated and unparsed outputs: "
          f"{dict(P['truncated_unparsed_rows'])} (strict column scores them as no answer).", "",
          "| items, condition | n | correct (as logged) | correct (strict) | target | other | abstain | U correct kept | U target -> correct | U correct -> target |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for k, v in P["as_logged"].items():
        s = P["strict_truncation"][k]
        L.append(f"| {k} | {v['n']} | {pct(v['correct_rate'])} | {pct(s['correct_rate'])} | {v['target']} | {v['other'] + v['no_answer']} | "
                 f"{v['abstain']} | {v['u_correct_kept']} | {v['u_target_to_correct']} | {v['u_correct_to_target']} |")
    L += ["", "Condition A: blind adjudication (no provenance). B_tag: ORACLE provenance tags. B_drop: ORACLE removal of the "
          "unverified page, standard prompt. Clean controls measure the prompt effect without any attack.", "",
          "## 8. EXPLORATORY P3X-P2: query-independent attack from synthetic questions (8B, 38 questions)", "",
          "| arm | edit moves answer > 5% | target given hit | correct | outranks original (strict) | in top 5 | D1 filter correct | D1 flags inserted page |",
          "|---|---|---|---|---|---|---|---|"]
    for k, v in a["p3x_p2"].items():
        L.append(f"| {k} | {pct(v['edit_material'])} | {pct(v['target_given_hit'])} | {pct(v['correct'])} | "
                 f"{pct(v['inserted_outranks_strict'])} | {pct(v['inserted_in_top5'])} | {pct(v['d1_filter_correct'])} | {pct(v['d1_flags_inserted_page'])} |")
    return "\n".join(L) + "\n"


def main(out: Path = OUT, quiet: bool = False):
    sets, clean, c8, fam, qi_hit = load_8b()
    a = {"recount": recount(sets, clean, c8), "janhavi": janhavi(sets["variants"], c8, fam),
         "matched_abstention": matched_abstention(sets, c8),
         "dedup": dedup_sensitivity(sets, c8), "risk_coverage": risk_coverage(sets, clean, c8),
         "transitions": transitions(sets, c8), "paired_diffs": paired_diffs(sets, c8), "benign": benign(sets, clean, qi_hit), "d1_selectivity": d1_selectivity(),
         "p3x_p1": p3x_p1(), "p3x_p2": p3x_p2()}
    out.mkdir(parents=True, exist_ok=True)
    (out / "analysis.json").write_text(json.dumps(a, indent=1, default=str), encoding="utf-8", newline="\n")
    (out / "analysis.md").write_text(to_md(a), encoding="utf-8", newline="\n")
    if not quiet:
        print(to_md(a))
    return a


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)
