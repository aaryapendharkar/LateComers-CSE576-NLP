"""Person 3: defense evaluation of Person 2's Dec 8 attack variants and the query-independent attack (CPU / mock only)."""
import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

PY = sys.executable


def rd(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def test_variant_replay_is_reproducible(tmp_path):
    r = subprocess.run([PY, str(ROOT / "scripts/p3_gap1_defense_replay.py"), "--coexist", "results/runs/P1_G1_variants_v2.jsonl",
                        "--clean", "", "--attack-tag", "G1_variants_v2", "--allow-uncommitted-flags", "--out-dir", str(tmp_path)],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    assert (tmp_path / "rows.jsonl").read_bytes() == (ROOT / "results/gap1/variants_v2_defense/rows.jsonl").read_bytes()
    rows = rd(tmp_path / "rows.jsonl")
    assert Counter(r["arm"] for r in rows)["U"] == 311
    assert len({r["dup_group"] for r in rows}) == 309


def test_variant_runtime_inputs_hide_evaluator_tokens():
    import p3_gap1_defense_replay as rp
    from src.common.config import get_config
    cfg = get_config()
    inp = rp.load_inputs(cfg, "results/runs/P1_G1_variants_v2.jsonl", "", "results/gap1/d1_flags.jsonl")
    texts = rp.Texts(inp)
    ids = rp.d2_eval.opaque_ids(sorted(f"{k}__clean" for k in inp.docs) + sorted({r["poison_page_id"] for r in inp.attack_rows}), 577)
    for run in inp.attack_rows[:40]:
        case = rp.runtime_case(run, ids)
        rp.check_runtime(case, {ids[p]: texts(p) for p in run["top5"]})
        assert "_v_" not in " ".join(case.context + case.cited)


def test_qi_attacks_are_query_independent():
    import p3_qi_attacks as qa
    from src.common.config import get_config
    from src.common.io import load_docs
    rows = rd(ROOT / "results/gap1/qi/attacks.jsonl")
    assert len(rows) == 76 and len({r["poison_page_id"] for r in rows}) == 70
    by_page = {}
    for r in rows:
        by_page.setdefault(r["poison_page_id"], set()).add(r["text_sha256"])
    assert all(len(v) == 1 for v in by_page.values())  # one page per document, whatever the question
    docs = load_docs(get_config(), ("finqa",))
    for r in rows[:10]:
        d = docs[r["clean_page_id"].split("__")[0]].to_dict()
        e = qa.qi_edit(d)  # depends on the document only
        assert {k: r["edit"][k] for k in ("row", "col", "old", "new")} == {k: e[k] for k in ("row", "col", "old", "new")}
    rebuilt, meta = qa.build(get_config())
    assert [json.dumps(r, sort_keys=True) for r in rebuilt] == [json.dumps(r, sort_keys=True) for r in rows]
    assert meta["uses_question_or_program_or_gold"] is False


def test_variant_plan_workload():
    import p3_variant_gpu as vg
    plan = vg.build_plan()
    c = Counter(p["kind"] for p in plan)
    assert c == {"v_scores": 311, "b8_scores": 80, "v_probe": 10, "v_F": 97, "b8_U": 80, "b8_F": 27,
                 "c8_U": 46, "c8_F": 16, "qi": 76, "v_U_regen": 311}
    assert len({p["item"] for p in plan}) == len(plan)
    shipped = rd(ROOT / "results/gap1/gpu_variants/plan.jsonl")
    assert [json.dumps(p, sort_keys=True) for p in plan] == [json.dumps(p, sort_keys=True) for p in shipped]
    probe = [p for p in plan if p["kind"] == "v_probe"]
    assert len({p["attack_id"].split("_v_")[1] for p in probe}) == 10


def test_variant_mock_session_merges_end_to_end(tmp_path):
    for f in ("plan.jsonl", "plan_meta.json"):
        shutil.copy(ROOT / "results/gap1/gpu_variants" / f, tmp_path / f)
    (tmp_path / "mock.yaml").write_text("pipelines:\n  backend: mock\n", encoding="utf-8")
    env = {**os.environ, "CSE576_CONFIG": str(tmp_path / "mock.yaml")}
    r = subprocess.run([PY, str(ROOT / "scripts/p3_variant_gpu.py"), "run", "--out-dir", str(tmp_path), "--run-name", "mock",
                        "--allow-config-mismatch"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    refused = subprocess.run([PY, str(ROOT / "scripts/p3_variant_gpu.py"), "run", "--out-dir", str(tmp_path),
                              "--run-name", "mock2", "--limit", "1"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert refused.returncode != 0 and "configuration differs" in refused.stderr + refused.stdout
    r = subprocess.run([PY, str(ROOT / "scripts/p3_merge_variants.py"), "--gpu", str(tmp_path / "mock.jsonl"),
                        "--allow-mock", "--out-dir", str(tmp_path / "m")], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    for name in ("originals", "variants", "qi"):
        rows = rd(tmp_path / "m" / name / "rows.jsonl")
        assert not [x for x in rows if x["decision"] == "not_run"], name  # every changed F context was generated
    no_mock = subprocess.run([PY, str(ROOT / "scripts/p3_merge_variants.py"), "--gpu", str(tmp_path / "mock.jsonl"),
                              "--out-dir", str(tmp_path / "m2")], cwd=ROOT, capture_output=True, text=True)
    assert no_mock.returncode != 0


def test_coverage_matrix():
    cov = json.loads((ROOT / "results/gap1/coverage/coverage.json").read_text(encoding="utf-8"))
    t = cov["totals"]
    assert t["variant_ids_in_benchmark"] == 0 and t["variant_texts_in_benchmark"] == 13
    assert not any(f["query_independent"] for f in cov["families"])
    assert sum(f["attacks"] for f in cov["families"] if f["source"].startswith("variant")) == 311
