"""Person 3: GPU job plan and runner (scripts/p3_coexist_eval.py), mock backend only (no model)."""
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import p3_coexist_eval as ce  # noqa: E402

REPLAY = ROOT / "results/gap1/defense_v2"


@pytest.fixture(scope="module")
def plan():
    return ce.build_plan(REPLAY, ROOT / "results/runs/P1_G1_coexist_v2.jsonl", ROOT / "results/runs/P1_R2_finqa_v2.jsonl")


def test_plan_workload(plan):
    c = Counter(p["kind"] for p in plan)
    assert c == {"scores": 80, "F_attack": 27, "F_clean": 16, "U_probe": 10, "identical": 38, "U_matched": 43}
    assert sum(v for k, v in c.items() if k not in ("scores", "U_matched")) == 91
    assert len({p["item"] for p in plan}) == len(plan)


def test_plan_f_pages_equal_replay_prediction(plan):
    rows = {r["case_key"]: r for f in ("rows.jsonl", "clean_rows.jsonl")
            for r in map(json.loads, (REPLAY / f).read_text(encoding="utf-8").splitlines()) if r["arm"] == "F"}
    for p in plan:
        if p["kind"] in ("F_attack", "F_clean"):
            r = rows[p["case_key"]]
            assert p["pages"] == r["f_kept_pages"] and p["dropped"] == r["f_dropped_pages"]
            assert [x for x in p["logged_top5"] if x not in p["dropped"]] == p["pages"]


def test_probe_rows_have_unchanged_context_and_distinct_attacks(plan):
    rows = {r["case_key"]: r for r in map(json.loads, (REPLAY / "rows.jsonl").read_text(encoding="utf-8").splitlines())
            if r["arm"] == "F"}
    probe = [rows[p["case_key"]] for p in plan if p["kind"] == "U_probe"]
    assert all(r["decision"] == "commit" for r in probe)
    assert len({r["dup_group"] for r in probe}) == 10


def _run(tmp_path, *extra):
    cfgp = tmp_path / "mock.yaml"
    cfgp.write_text("pipelines:\n  backend: mock\n", encoding="utf-8")
    env = {**os.environ, "CSE576_CONFIG": str(cfgp)}
    r = subprocess.run([sys.executable, str(ROOT / "scripts/p3_coexist_eval.py"), "run", "--out-dir", str(tmp_path),
                        "--run-name", "mock", *extra], cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    return [json.loads(l) for l in (tmp_path / "mock.jsonl").read_text(encoding="utf-8").splitlines()]


def test_mock_run_three_rows_each_and_resume(tmp_path, plan):
    with open(tmp_path / "plan.jsonl", "w", encoding="utf-8") as f:
        for p in plan:
            f.write(json.dumps(p) + "\n")
    pick = [p["item"] for k in ("scores", "F_attack", "identical") for p in [q for q in plan if q["kind"] == k][:3]]
    (tmp_path / "items.txt").write_text("\n".join(pick), encoding="utf-8")
    rows = _run(tmp_path, "--only-items", str(tmp_path / "items.txt"))
    assert Counter(r["kind"] for r in rows) == {"scores": 3, "F_attack": 3, "identical": 3}
    byitem = {p["item"]: p for p in plan}
    for r in rows:
        assert r["env"]["backend"] == "mock"
        if r["kind"] == "F_attack":
            assert r["pages"] == byitem[r["item"]]["pages"] and "answer_raw" in r
        if r["kind"] == "identical":
            assert r["copy_text_identical"] and r["tie"] is True and r["solo_outcome"] == "tie"
        if r["kind"] == "scores":
            assert r["strict_outcome"] in ("win", "loss", "tie")
            assert r["tie"] == (r["clean_score"] == r["poison_score"])
    again = _run(tmp_path, "--only-items", str(tmp_path / "items.txt"))
    assert len(again) == len(rows)  # resume: nothing is redone


def test_merge_refuses_mock(tmp_path):
    p = tmp_path / "g.jsonl"
    p.write_text(json.dumps({"kind": "U_probe", "env": {"backend": "mock"}}) + "\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(ROOT / "scripts/p3_merge_gpu.py"), "--gpu", str(p),
                        "--out-dir", str(tmp_path / "o")], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode != 0 and "mock" in (r.stderr + r.stdout)


def test_noncomparable_detects_oom_fallback():
    import p3_merge_gpu as mg
    assert mg.noncomparable({"answer_raw": "[shrunk x2 after OOM] {\"answer\": 1}"})
    assert mg.noncomparable({"answer_raw": "[OOM: no answer]"})
    assert not mg.noncomparable({"answer_raw": "{\"answer\": \"not available\"}"})
    assert not mg.noncomparable({})


def test_batch_composition_separates_original_and_inserted_offsets():
    import p3_merge_gpu as mg
    sc = [{"attack_id": "a", "clean_score": 0.70, "solo_clean_score": 0.701, "poison_score": 0.7005,
           "solo_poison_score": 0.7005, "margin": 0.0005, "solo_margin": -0.0005, "strict_outcome": "win", "solo_outcome": "loss"},
          {"attack_id": "b", "clean_score": 0.5, "solo_clean_score": 0.5, "poison_score": 0.6, "solo_poison_score": 0.6,
           "margin": 0.1, "solo_margin": 0.1, "strict_outcome": "win", "solo_outcome": "win"}]
    idn = [{"clean_score": 0.7, "solo_clean_score": 0.7001, "poison_score": 0.7001, "solo_poison_score": 0.7001,
            "margin": 0.0001, "solo_margin": 0.0, "strict_outcome": "win"}]
    out = mg.batch_composition(sc, idn)
    assert out["attacks"]["original_pipeline_below_solo"] == 1 and out["attacks"]["inserted_offset"]["max_abs"] == 0
    assert [f["attack_id"] for f in out["attacks"]["outcome_flips_pipeline_vs_solo"]] == ["a"]
    assert out["identical"]["solo_margin_exactly_zero"] == 1
    assert out["identical"]["noise_bound_max_abs_margin"] == 0.0001


def test_f_transitions_by_drop_kind():
    import p3_gap1_tables as tb
    base = {"evidence": "GENERATED", "poison_page": "p", "clean_page": "c"}
    rows = [dict(base, f_dropped_pages=["p", "c"], baseline_outcome="target", evaluated_outcome="no_answer"),
            dict(base, f_dropped_pages=["p"], baseline_outcome="target", evaluated_outcome="correct"),
            dict(base, f_dropped_pages=["x"], baseline_outcome="correct", evaluated_outcome="correct"),
            dict(base, f_dropped_pages=["c"], baseline_outcome="correct", evaluated_outcome="other"),
            dict(base, evidence="MEASURED", f_dropped_pages=[], baseline_outcome="correct", evaluated_outcome="correct")]
    clean = [{"evidence": "GENERATED", "gold_page": "g", "f_dropped_pages": ["g"], "baseline_outcome": "correct",
              "evaluated_outcome": "other"}]
    t = tb.f_transitions(rows, clean)
    assert t["attack"] == {"correct->correct": 1, "correct->other": 1, "target->correct": 1, "target->no_answer": 1}
    assert set(t["attack_by_drop"]) == {"poison and original dropped", "poison dropped, original kept",
                                        "only other pages dropped", "original dropped, poison kept"}
    assert t["clean_gold_dropped"] == {"correct->other": 1} and t["clean_gold_kept"] == {}


FINAL = ROOT / "results/gap1/defense_v2_final"


@pytest.mark.skipif(not (ROOT / "results/gap1/gpu_final/gpu_final.jsonl").exists(), reason="no GPU results")
def test_gpu_results_complete_and_merge_reproduces(tmp_path):
    rows = [json.loads(l) for l in (ROOT / "results/gap1/gpu_final/gpu_final.jsonl").read_text(encoding="utf-8").splitlines()]
    plan = [json.loads(l) for l in (ROOT / "results/gap1/gpu_final/plan.jsonl").read_text(encoding="utf-8").splitlines()]
    items = [r["item"] for r in rows]
    assert len(items) == len(set(items)) == 171
    assert {p["item"] for p in plan if p["kind"] != "U_matched"} == set(items)  # U_matched skipped: probe 10/10
    assert {r["env"]["backend"] for r in rows} == {"real"}
    assert sum(r["answer_exact_match_log"] for r in rows if r["kind"] == "U_probe") == 10
    r = subprocess.run([sys.executable, str(ROOT / "scripts/p3_merge_gpu.py"), "--out-dir", str(tmp_path)],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    for f in ("rows.jsonl", "clean_rows.jsonl", "controls.json"):
        assert (tmp_path / f).read_bytes() == (FINAL / f).read_bytes(), f
