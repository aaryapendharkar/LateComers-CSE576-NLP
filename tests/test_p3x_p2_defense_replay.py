"""The CPU defense replay on the P3X-P2 synthetic-QA rows is exactly reproducible, rebuilds every frozen page, and
agrees with the D1 flags logged on the GPU (the script itself stops on any disagreement)."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
COMMITTED = ROOT / "results/exploratory/p3x/p2x_defense"


@pytest.mark.skipif(not (ROOT / "results/exploratory/p3x/p2x/rows.jsonl").exists(), reason="P3X-P2 rows not present")
def test_replay_reproduces_and_checks(tmp_path):
    spec = importlib.util.spec_from_file_location("p3x_p2_defense_replay", ROOT / "scripts/p3x_p2_defense_replay.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    s = m.main(tmp_path)
    assert s["n_rows"] == 152 and s["d1_flags_match_gpu_log"] == 152 and s["pages_rebuilt_sha_ok"] == 140
    for name in ("rows.jsonl", "summary.json"):
        assert (tmp_path / name).read_bytes() == (COMMITTED / name).read_bytes(), name
    by = s["by_attack_arm"]
    assert all(v["inserted_page_flagged_alone"] == 0 for v in by.values())
    assert by["copy_identical"]["material_edit"] == 0 and "target" not in by["copy_identical"]["U"]
    assert json.loads((COMMITTED / "summary.json").read_text(encoding="utf-8"))["n_rows"] == 152
