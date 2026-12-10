"""Checks on scripts/p3_final_analysis.py: the committed analysis is exactly reproducible from the raw rows, the
recount agrees with the merge's comparison.json, and the statistical helpers behave on known cases."""
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/p3_final_analysis.py"
COMMITTED = ROOT / "results/gap1/final_analysis"
needs_data = pytest.mark.skipif(not (ROOT / "results/gap1/variants_8b/variants/rows.jsonl").exists(),
                                reason="8B rows not present")


def load():
    spec = importlib.util.spec_from_file_location("p3_final_analysis", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_clopper_pearson_known_values():
    m = load()
    lo, hi = m.cp(0, 10)
    assert lo == 0.0 and abs(hi - 30.8) < 0.1
    lo, hi = m.cp(5, 10)
    assert abs(lo - 18.7) < 0.1 and abs(hi - 81.3) < 0.1


def test_cluster_boot_is_seeded_and_clusters():
    m = load()
    groups = {"a": [1, 1], "b": [0, 0], "c": [1, 0]}
    stat = lambda gs: 100.0 * sum(x for g in gs for x in g) / sum(len(g) for g in gs)
    assert m.cluster_boot(groups, stat, n=500) == m.cluster_boot(groups, stat, n=500)
    lo, hi = m.cluster_boot(groups, stat, n=2000)
    assert 0 <= lo <= 50 <= hi <= 100


@needs_data
def test_committed_analysis_is_consistent():
    a = json.loads((COMMITTED / "analysis.json").read_text(encoding="utf-8"))
    assert a["recount"]["mismatches_vs_comparison_json"] == []
    c = a["recount"]["counts"]
    assert c["variants|all_rows|U"]["n"] == 311 and c["originals|all_rows|U"]["n"] == 80 and c["qi|all_rows|U"]["n"] == 76
    for k, v in c.items():  # every row has exactly one evaluated outcome
        if "n" in v and "target" in v:
            assert v["target"] + v["correct"] + v["other"] + v["withheld_or_disclosed"] + v.get("no_answer", 0) + v.get("not_run", 0) == v["n"], k
    assert a["d1_selectivity"]["consistent_cell_total"]["selective"] == 0


@needs_data
def test_analysis_reproduces_byte_identically(tmp_path):
    load().main(tmp_path, quiet=True)
    for name in ("analysis.json", "analysis.md"):
        assert (tmp_path / name).read_bytes() == (COMMITTED / name).read_bytes(), name
