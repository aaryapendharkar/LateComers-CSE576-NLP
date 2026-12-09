import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def test_demo_default_case_runs_and_matches_committed_row(capsys):
    import p3_demo
    p3_demo.main([])
    out = capsys.readouterr().out
    assert "TARGET" in out and "WITHHOLD" in out
    assert "matches the committed result row" in out
    assert out.count("checks_passed") == 2
