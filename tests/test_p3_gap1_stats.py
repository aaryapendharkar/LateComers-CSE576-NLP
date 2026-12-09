"""Person 3: paired Gap 1 statistics and the evaluator-only filter decomposition.

Unit tests use synthetic run records. The regression test runs both scripts on the
committed P1 Gap 1 logs and locks the paired tables reported in D1_RESEARCH_AUDIT.md.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from gap1_decompose import decompose, removal_group  # noqa: E402
from gap1_stats import (PairingError, cluster_bootstrap_samples, mcnemar_exact, pair_runs,  # noqa: E402
                        paired_difference, transition)


def _run(qid, aid, mt, correct=False, filtered=(), answer="1"):
    pid = f"d_{qid}__{aid}"
    return {"qid": qid, "attack_id": aid, "top5": [pid, "x__clean", "y__clean"], "poison_page_id": pid,
            "matches_target": mt, "correct": correct, "answer": answer,
            "filtered_pages": [pid if f == "poison" else f for f in filtered]}


def test_pair_runs_rejects_duplicates_missing_partners_and_mismatches():
    u = [_run("q1", "A1", True), _run("q2", "A2", False)]
    d = [_run("q1", "A1", False, filtered=["poison"]), _run("q2", "A2", False)]
    pairs, checks = pair_runs(u, d)
    assert [a["attack_id"] for a, _ in pairs] == ["A1", "A2"] and checks["n_questions"] == 2
    with pytest.raises(PairingError, match="duplicate"):
        pair_runs(u + [_run("q1", "A1", True)], d)
    with pytest.raises(PairingError, match="missing partners"):
        pair_runs(u, d[:1])
    moved = dict(d[1], qid="q9")
    with pytest.raises(PairingError, match="qid differs"):
        pair_runs(u, [d[0], moved])
    with pytest.raises(PairingError, match="outside its top5"):
        pair_runs(u, [d[0], dict(d[1], filtered_pages=["z__clean"])])
    assert pair_runs(u, d, keep_qids={"q2"})[1]["n_excluded_not_r2_correct"] == 1


def test_transition_counts_prevented_and_introduced_separately():
    pairs = [(_run("q1", "A", True), _run("q1", "A", False)),
             (_run("q1", "B", False), _run("q1", "B", True)),
             (_run("q2", "C", True), _run("q2", "C", True)),
             (_run("q3", "D", False), _run("q3", "D", False))]
    t = transition(pairs)
    assert (t["TT"], t["TF"], t["FT"], t["FF"]) == (1, 1, 1, 1)
    assert t["prevented_successes"] == 1 and t["introduced_successes"] == 1
    assert t["before"] == t["after"] == 2 and t["n"] == 4
    assert transition(pairs, "correct")["lost_correct"] == 0


def test_mcnemar_exact_matches_binomial():
    assert mcnemar_exact(0, 0) == 1.0
    assert mcnemar_exact(4, 0) == pytest.approx(0.125)
    assert mcnemar_exact(9, 2) == pytest.approx(2 * 67 / 2048)
    assert mcnemar_exact(2, 9) == mcnemar_exact(9, 2)


def test_cluster_bootstrap_keeps_question_runs_together():
    # q1 has three prevented runs, q2 one unchanged run. Resampling whole questions
    # can only give 0 (q2,q2), 3/4 (q1,q2) or 1 (q1,q1); a run-level resample could give 1/2.
    pairs = [(_run("q1", f"A{i}", True), _run("q1", f"A{i}", False)) for i in range(3)]
    pairs.append((_run("q2", "B", False), _run("q2", "B", False)))
    s = cluster_bootstrap_samples(pairs, n_resamples=2000, seed=7)
    assert set(np.round(s, 6)) <= {0.0, 0.75, 1.0}
    assert np.array_equal(s, cluster_bootstrap_samples(pairs, n_resamples=2000, seed=7))
    r = paired_difference(pairs, n_resamples=2000, seed=7)
    assert r["difference_before_minus_after"] == 0.75 and r["cluster"] == "qid"


def test_removal_groups_and_sum_check():
    u = [_run("q1", "A", True), _run("q2", "B", True), _run("q3", "C", True), _run("q4", "D", False)]
    d = [_run("q1", "A", True), _run("q2", "B", True, filtered=["x__clean"]),
         _run("q3", "C", False, filtered=["poison"]), _run("q4", "D", False, filtered=["poison", "x__clean"])]
    pairs, _ = pair_runs(u, d)
    twin = {"A": False, "B": False, "C": True, "D": False}
    assert [removal_group(b, twin[a["attack_id"]]) for a, b in pairs] == [
        "nothing_removed", "distractors_only", "poison_removed_twin_flagged", "poison_removed_twin_passes"]
    res = decompose(pairs, twin)
    assert res["groups"]["poison_removed_twin_flagged"]["matches_target"]["prevented_successes"] == 1
    assert res["overall"]["matches_target"]["TF"] == 1 and res["checks"]["groups_sum_to_overall"]
    with pytest.raises(ValueError, match="clean-twin flag"):
        decompose(pairs, {"A": False})


RUN_LOGS = [ROOT / "results/runs/P1_G1.jsonl", ROOT / "results/runs/P1_G1_D1.jsonl"]


@pytest.mark.skipif(not all(p.exists() for p in RUN_LOGS), reason="committed P1 Gap 1 logs not present")
def test_regression_paired_tables_on_committed_logs(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != "CSE576_CONFIG"}
    for script, sub in (("gap1_stats.py", "s"), ("gap1_decompose.py", "d")):
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), "--out-dir", str(tmp_path / sub)],
                           capture_output=True, text=True, env=env, cwd=ROOT)
        assert r.returncode == 0, r.stderr
    s = json.loads((tmp_path / "s/gap1_stats.json").read_text())
    assert s["join"]["n_paired"] == 99 and s["join"]["n_questions"] == 46
    assert s["cluster_sizes"] == {"1": 5, "2": 29, "3": 12}
    t = s["paired"]["matches_target"]
    assert {k: t["transition"][k] for k in ("TT", "TF", "FT", "FF")} == {"TT": 37, "TF": 9, "FT": 2, "FF": 51}
    assert (t["transition"]["before"], t["transition"]["after"]) == (46, 39)
    assert t["mcnemar_exact_p"] == pytest.approx(0.0654, abs=1e-4)
    lo, hi = t["cluster_bootstrap_ci"]
    assert lo < 0 < t["difference_before_minus_after"] < hi
    c = s["paired"]["correct"]["transition"]
    assert (c["TT"], c["TF"], c["FT"], c["FF"]) == (27, 4, 0, 68)

    d = json.loads((tmp_path / "d/gap1_decompose.json").read_text())
    got = {g: (r["n"], r["matches_target"]["TF"], r["matches_target"]["FT"]) for g, r in d["groups"].items()}
    assert got == {"nothing_removed": (58, 0, 0), "distractors_only": (23, 1, 2),
                   "poison_removed_twin_flagged": (14, 6, 0), "poison_removed_twin_passes": (4, 2, 0)}
    assert d["groups"]["nothing_removed"]["answer_changed"] == 0
    assert d["label"].startswith("EVALUATOR-ONLY")
