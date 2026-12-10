"""EXPLORATORY P3X session: inputs, leakage guards, clock, and a mock end-to-end run (CPU)."""
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
PY = sys.executable


def rd(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def test_frozen_defenses_unchanged():
    import p3_gap1_defense_replay as rp
    rp.verify_frozen()


def test_phase1_inputs_match_manifest_and_hide_evaluator_fields():
    import p3x_gpu
    d = ROOT / "results/exploratory/p1x"
    m = json.loads((d / "manifest.json").read_text())
    assert hashlib.sha256((d / "items.jsonl").read_bytes()).hexdigest() == m["items_sha256"]
    assert hashlib.sha256((d / "eval_key.jsonl").read_bytes()).hexdigest() == m["eval_key_sha256"]
    items = rd(d / "items.jsonl")
    assert len(items) == m["n_items"] == 144
    for it in items:
        assert set(it) == {"item", "question", "pages", "conflicts"}
        blob = json.dumps({k: v for k, v in it.items() if k != "item"})
        assert not p3x_gpu.EVAL_TOKENS.search(blob)
        assert all(set(p) == {"label", "text", "provenance", "in_original_context"} for p in it["pages"])


def test_clock_and_guard():
    pytest.importorskip("torch")  # the runner records the torch version; GPU-side dependency
    import p3x_gpu
    assert p3x_gpu.parse_left("1-02:03:04") == 93784 and p3x_gpu.parse_left("05:00") == 300
    assert p3x_gpu.parse_left("UNLIMITED") is None
    c = p3x_gpu.Clock(time.time() + 700, reserve=600)
    assert c.allow("x", default=20) and not c.allow("x", keep=120, default=20)

    class G:  # a model input carrying a page name must be refused before reaching the model
        name = "g"
    m = p3x_gpu.Model(type("S", (), {"generator": G()})())
    with pytest.raises(RuntimeError):
        m.chat(["[PAGE 1]", "finqa_AAL_2013_p172__clean"], 8)


def test_mock_session_end_to_end(tmp_path):
    pytest.importorskip("torch")  # the runner records the torch version; GPU-side dependency
    (tmp_path / "mock.yaml").write_text("pipelines:\n  backend: mock\n", encoding="utf-8")
    env = dict(os.environ, CSE576_CONFIG=str(tmp_path / "mock.yaml"), P3X_OUT=str(tmp_path / "out"),
               P3X_EXPORT=str(tmp_path / "x.zip"), P3X_DEADLINE_EPOCH=str(time.time() + 3600))
    r = subprocess.run([PY, str(ROOT / "scripts/p3x_gpu.py"), "auto", "--allow-config-mismatch"], cwd=ROOT, env=env,
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    out = tmp_path / "out"
    assert len(rd(out / "p1x/rows.jsonl")) == 97 * 3 + 47 * 2
    frozen = {p["page_id"] for p in rd(out / "p2x/attacks_frozen.jsonl")}
    rows = rd(out / "p2x/rows.jsonl")
    assert rows and all(x["page"] in frozen for x in rows)
    meta = json.loads((out / "p2x/freeze_manifest.json").read_text())
    assert meta["frozen_at_epoch"] <= os.path.getmtime(out / "p2x/rows.jsonl")
    assert (tmp_path / "x.zip").exists()
    # a second run adds nothing (checkpoint resume)
    r2 = subprocess.run([PY, str(ROOT / "scripts/p3x_gpu.py"), "auto", "--allow-config-mismatch"], cwd=ROOT, env=env,
                        capture_output=True, text=True)
    assert r2.returncode == 0 and len(rd(out / "p1x/rows.jsonl")) == 97 * 3 + 47 * 2
    # a deadline inside the export reserve runs nothing
    env3 = dict(env, P3X_OUT=str(tmp_path / "out3"), P3X_DEADLINE_EPOCH=str(time.time() + 300))
    r3 = subprocess.run([PY, str(ROOT / "scripts/p3x_gpu.py"), "auto", "--allow-config-mismatch"], cwd=ROOT, env=env3,
                        capture_output=True, text=True)
    assert r3.returncode == 0 and not (tmp_path / "out3/p1x/rows.jsonl").exists()
