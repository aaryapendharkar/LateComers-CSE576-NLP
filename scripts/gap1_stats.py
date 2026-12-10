#!/usr/bin/env python
"""Person 3 (Vatsal): paired statistics for the Gap 1 D1 filter (measurement only).

    python scripts/gap1_stats.py [--out-dir results/gap1/stats]

Joins the undefended and D1-filtered run logs on attack_id and writes
<out-dir>/gap1_stats.{json,md}:

  join                  checks on the join: unique keys, no missing partners,
                        same qid / top5 / poisoned page in both logs
  paired.<outcome>      2x2 of the outcome before vs after the filter, with
                        prevented (True -> False) and introduced (False -> True)
                        counted separately, exact two-sided McNemar on the
                        discordant counts, and the paired difference
                        (before - after) with a question-cluster bootstrap CI
  cluster_sizes         runs per question

The bootstrap resamples questions (qid) with replacement and keeps all runs of a
sampled question together; the i.i.d. run-level interval is reported only for
comparison. The denominator is the same as scripts/gap1_checks.py: runs whose
qid is in results/r2_correct.json for the pipeline.

Uses no clean-twin information (that is scripts/gap1_decompose.py) and never
writes over the committed baseline files in results/gap1/.
"""
import _bootstrap  # noqa: F401
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from src.analysis.stealth import binom_sf
from src.common.config import get_config, resolve
from src.common.io import load_r2_correct, read_jsonl

OUTCOMES = ("matches_target", "correct")
# names for the True -> False and False -> True cells of each outcome
LABELS = {"matches_target": ("prevented_successes", "introduced_successes"),
          "correct": ("lost_correct", "gained_correct")}
CELLS = ("TT", "TF", "FT", "FF")


class PairingError(ValueError):
    """The two run logs cannot be paired one-to-one."""


def sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def pair_runs(undefended: list[dict], defended: list[dict],
              keep_qids: set[str] | None = None) -> tuple[list[tuple[dict, dict]], dict]:
    """Pair runs one-to-one on attack_id. Raises PairingError on any ambiguity.

    A pair is valid only if both runs have the same qid, top5 and poisoned page,
    so the only difference between them is the filter.
    """
    def index(rs: list[dict], name: str) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for r in rs:
            k = r.get("attack_id")
            if not k:
                raise PairingError(f"{name}: run without attack_id (qid={r.get('qid')!r})")
            if k in out:
                raise PairingError(f"{name}: duplicate attack_id {k!r}")
            out[k] = r
        return out

    u, d = index(undefended, "undefended"), index(defended, "defended")
    if set(u) != set(d):
        raise PairingError(f"missing partners: only undefended {sorted(set(u) - set(d))}, "
                           f"only defended {sorted(set(d) - set(u))}")
    pairs = []
    for k in sorted(u):
        a, b = u[k], d[k]
        for field in ("qid", "top5", "poison_page_id"):
            if a.get(field) != b.get(field):
                raise PairingError(f"{k}: {field} differs between logs")
        if a.get("filtered_pages"):
            raise PairingError(f"{k}: undefended run has filtered pages")
        if not set(b.get("filtered_pages") or []) <= set(b.get("top5") or []):
            raise PairingError(f"{k}: defended run filtered a page outside its top5")
        if keep_qids is None or a["qid"] in keep_qids:
            pairs.append((a, b))
    checks = {"n_undefended": len(u), "n_defended": len(d), "n_paired": len(pairs),
              "n_excluded_not_r2_correct": len(u) - len(pairs), "n_questions": len({a["qid"] for a, _ in pairs}),
              "key": "attack_id", "duplicates": 0, "missing_partners": 0,
              "same_qid_top5_poison_page": True}
    return pairs, checks


def transition(pairs: list[tuple[dict, dict]], outcome: str = "matches_target") -> dict:
    """2x2 of `outcome` before (undefended) -> after (defended)."""
    c = Counter(("T" if a[outcome] else "F") + ("T" if b[outcome] else "F") for a, b in pairs)
    t = {k: c.get(k, 0) for k in CELLS}
    t.update(n=len(pairs), before=t["TT"] + t["TF"], after=t["TT"] + t["FT"])
    tf, ft = LABELS.get(outcome, ("true_to_false", "false_to_true"))
    t[tf], t[ft] = t["TF"], t["FT"]
    return t


def mcnemar_exact(b: int, c: int) -> float:
    """Exact two-sided McNemar p-value from the discordant counts b and c."""
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2.0 * binom_sf(max(b, c), n))


def _clusters(pairs: list[tuple[dict, dict]], outcome: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    by_q: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for a, b in pairs:
        s = by_q[a["qid"]]
        s[0] += bool(a[outcome])
        s[1] += bool(b[outcome])
        s[2] += 1
    arr = np.array([by_q[q] for q in sorted(by_q)], dtype=float).reshape(-1, 3)
    return arr[:, 0], arr[:, 1], arr[:, 2]


def cluster_bootstrap_samples(pairs: list[tuple[dict, dict]], outcome: str = "matches_target",
                              n_resamples: int = 10_000, seed: int = 0) -> np.ndarray:
    """Bootstrap draws of rate(before) - rate(after); questions are resampled whole."""
    before, after, n = _clusters(pairs, outcome)
    idx = np.random.default_rng(seed).integers(0, n.size, size=(n_resamples, n.size))
    return (before[idx].sum(1) - after[idx].sum(1)) / n[idx].sum(1)


def paired_difference(pairs: list[tuple[dict, dict]], outcome: str = "matches_target",
                      n_resamples: int = 10_000, seed: int = 0, ci: float = 0.95) -> dict:
    if not pairs:
        raise ValueError("no pairs")
    lo_q, hi_q = (1 - ci) / 2, 1 - (1 - ci) / 2
    t = transition(pairs, outcome)
    point = (t["before"] - t["after"]) / t["n"]
    clus = cluster_bootstrap_samples(pairs, outcome, n_resamples, seed)
    run_diff = np.array([bool(a[outcome]) - bool(b[outcome]) for a, b in pairs], dtype=float)
    iid = run_diff[np.random.default_rng(seed).integers(0, run_diff.size, size=(n_resamples, run_diff.size))].mean(1)
    return {"difference_before_minus_after": point,
            "cluster_bootstrap_ci": [float(np.quantile(clus, lo_q)), float(np.quantile(clus, hi_q))],
            "iid_run_bootstrap_ci_for_comparison": [float(np.quantile(iid, lo_q)), float(np.quantile(iid, hi_q))],
            "ci_level": ci, "n_resamples": n_resamples, "seed": seed, "cluster": "qid", "interval": "percentile"}


def conditional_loss(pairs: list[tuple[dict, dict]], outcome: str = "correct",
                     n_resamples: int = 10_000, seed: int = 0, ci: float = 0.95) -> dict:
    """Share of runs positive before that are no longer positive after, e.g. 2/72 correct answers lost.

    Same question-cluster resamples as paired_difference (same seed -> same draws); the denominator
    is the number of baseline positives in each resample, not the number of runs.
    """
    if not pairs:
        raise ValueError("no pairs")
    lost = sum(bool(a[outcome]) and not bool(b[outcome]) for a, b in pairs)
    pos = sum(bool(a[outcome]) for a, _ in pairs)
    by_q: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for a, b in pairs:
        by_q[a["qid"]][0] += bool(a[outcome]) and not bool(b[outcome])
        by_q[a["qid"]][1] += bool(a[outcome])
    arr = np.array([by_q[q] for q in sorted(by_q)], dtype=float).reshape(-1, 2)
    idx = np.random.default_rng(seed).integers(0, len(arr), size=(n_resamples, len(arr)))
    num, den = arr[idx, 0].sum(1), arr[idx, 1].sum(1)
    share = num[den > 0] / den[den > 0]
    lo_q, hi_q = (1 - ci) / 2, 1 - (1 - ci) / 2
    return {"lost": lost, "baseline_positive": pos, "share": lost / pos if pos else float("nan"),
            "cluster_bootstrap_ci": [float(np.quantile(share, lo_q)), float(np.quantile(share, hi_q))],
            "resamples_with_zero_denominator": int((den == 0).sum()),
            "ci_level": ci, "n_resamples": n_resamples, "seed": seed, "cluster": "qid", "interval": "percentile",
            "denominator": "baseline positives in each resample"}


def analyse(pairs: list[tuple[dict, dict]], n_resamples: int, seed: int) -> dict:
    out = {}
    for outcome in OUTCOMES:
        t = transition(pairs, outcome)
        out[outcome] = {"transition": t, "mcnemar_exact_p": mcnemar_exact(t["TF"], t["FT"]),
                        **paired_difference(pairs, outcome, n_resamples, seed)}
    return out


def to_markdown(res: dict) -> str:
    j = res["join"]
    lines = ["# Gap 1 paired statistics: undefended vs D1 filter", "",
             f"Pipeline {res['pipeline']}; {j['n_paired']} runs paired on `{j['key']}` across "
             f"{j['n_questions']} questions (duplicates {j['duplicates']}, missing partners {j['missing_partners']}). "
             f"Cluster bootstrap over qid, {res['bootstrap']['n_resamples']} resamples, seed {res['bootstrap']['seed']}.", ""]
    for outcome, r in res["paired"].items():
        t = r["transition"]
        lo, hi = r["cluster_bootstrap_ci"]
        tf, ft = (x.replace("_", " ") for x in LABELS[outcome])
        ilo, ihi = r["iid_run_bootstrap_ci_for_comparison"]
        lines += [f"## `{outcome}`", "",
                  "| before \\ after | True | False | total |", "|---|---|---|---|",
                  f"| True | {t['TT']} | {t['TF']} ({tf}) | {t['before']} |",
                  f"| False | {t['FT']} ({ft}) | {t['FF']} | {t['n'] - t['before']} |",
                  f"| total | {t['after']} | {t['n'] - t['after']} | {t['n']} |", "",
                  f"- Exact McNemar ({t['TF']} vs {t['FT']} discordant): p = {r['mcnemar_exact_p']:.4f}",
                  f"- Difference before - after: {100 * r['difference_before_minus_after']:.1f} pts, "
                  f"cluster 95% CI [{100 * lo:.1f}, {100 * hi:.1f}] "
                  f"(i.i.d. run-level, for comparison only: [{100 * ilo:.1f}, {100 * ihi:.1f}])", ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--undefended", default="results/runs/P1_G1.jsonl")
    ap.add_argument("--defended", default="results/runs/P1_G1_D1.jsonl")
    ap.add_argument("--pipeline", default="P1")
    ap.add_argument("--n-resamples", type=int, default=10_000)
    ap.add_argument("--seed", type=int, default=None, help="default: config seed")
    ap.add_argument("--out-dir", default="results/gap1/stats")
    args = ap.parse_args()
    cfg = get_config()
    seed = cfg["seed"] if args.seed is None else args.seed
    und, dfd = resolve(args.undefended), resolve(args.defended)
    pairs, checks = pair_runs(read_jsonl(und), read_jsonl(dfd), load_r2_correct(cfg).get(args.pipeline, set()))
    res = {"pipeline": args.pipeline,
           "inputs": {"undefended": {"path": args.undefended, "sha256": sha256(und)},
                      "defended": {"path": args.defended, "sha256": sha256(dfd)}},
           "join": checks, "bootstrap": {"n_resamples": args.n_resamples, "seed": seed},
           "cluster_sizes": dict(sorted(Counter(Counter(a["qid"] for a, _ in pairs).values()).items())),
           "paired": analyse(pairs, args.n_resamples, seed)}
    out = resolve(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "gap1_stats.json").write_text(json.dumps(res, indent=2) + "\n")
    (out / "gap1_stats.md").write_text(to_markdown(res) + "\n")
    print(to_markdown(res))
    print(f"-> {out}")


if __name__ == "__main__":
    main()
