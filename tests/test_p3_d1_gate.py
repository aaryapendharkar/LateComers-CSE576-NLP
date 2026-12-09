"""Person 3: D1 answer gate (AG-0.1): support coordinates, frozen decision rules, leakage guard.

These tests fix the handling of repeated values, multiple derivations, missing
citations and missing support before any run log is scored.
"""
import ast
import inspect
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from src.defenses import d1_gate, d1_support  # noqa: E402
from src.defenses.d1_gate import CellRef, GateInputError, decide, failed_cells  # noqa: E402
from src.defenses.d1_input import page_from_markdown  # noqa: E402
from src.defenses.d1_support import (FOUND, NO_DERIVATION, NO_NUMERIC_ANSWER, answer_target,  # noqa: E402
                                     find_support)
from src.defenses.reconcile import diagnose  # noqa: E402

# Column 2019 fails (30 + 50 != 90); column 2018 passes (20 + 40 = 60).
# The memo row sits below the total, so it is in no check, and its 2019 value
# equals the failed component b|2019 = 50.
BROKEN = """Amounts in millions
| item | 2019 | 2018 |
| --- | --- | --- |
| a | 30 | 20 |
| b | 50 | 40 |
| total | 90 | 60 |
| memo | 50 | 45 |
"""
CONSISTENT = """Amounts in millions
| item | 2019 | 2018 |
| --- | --- | --- |
| c | 50 | 7 |
| d | 25 | 8 |
| total | 75 | 15 |
"""


def _support_cells(decision):
    return {(c.page, c.row, c.col) for c in decision.support.cells}


def test_failed_cells_are_coordinates_not_values():
    page = page_from_markdown(BROKEN)
    cells, collisions = failed_cells("page_0", page, diagnose(page))
    assert cells == {CellRef("page_0", 0, 1), CellRef("page_0", 1, 1), CellRef("page_0", 2, 1)}
    assert CellRef("page_0", 3, 1) not in cells  # memo|2019 = 50, same value as the failed b|2019
    assert collisions == 0


def test_repeated_value_same_page_keeps_cells_distinct():
    d = decide("50", {"page_0": BROKEN}, ["page_0"])
    assert _support_cells(d) == {("page_0", 1, 1), ("page_0", 3, 1)}
    assert d.support.ambiguous and d.support.complexity == 1
    assert d.derivations_touching_failed == 1  # only b|2019, not memo|2019
    assert d.record()["failed_support_cells"] == [["page_0", "1", "1"]]
    assert d.abstain and d.reason == "support_failed"  # rule G3: any minimal derivation


def test_repeated_value_across_pages_follows_the_cited_cell():
    pages = {"page_0": BROKEN, "page_1": CONSISTENT}
    kept = decide("50", pages, ["page_1"])
    assert not kept.abstain and kept.reason == "support_clean"
    assert _support_cells(kept) == {("page_1", 0, 1)}
    assert decide("50", pages, ["page_0"]).abstain


def test_multiple_two_operand_derivations_any_rule():
    # 10 = a|2019 - a|2018 (failed cell a|2019) and 10 = b|2019 - b|2018 (failed b|2019); no cell prints 10.
    d = decide("10", {"page_0": BROKEN}, ["page_0"])
    assert d.support.status == FOUND and d.support.complexity == 2
    assert d.support.ambiguous and len(d.support.derivations) == 6
    # 60 - 50 and 50 - 40 via memo|2019 avoid failed cells; rule G3 still abstains.
    assert 0 < d.derivations_touching_failed == 4 < len(d.support.derivations)
    assert d.abstain
    # All derivations on the consistent page are clean: kept, however many there are.
    c = decide("25", {"page_0": CONSISTENT}, ["page_0"])
    assert c.support.status == FOUND and not c.failed_cells and not c.abstain


def test_identity_preferred_over_two_operand_derivations():
    d = decide("30", {"page_0": BROKEN}, ["page_0"])  # also 50 - 20, 90 - 60, ...
    assert d.support.complexity == 1
    assert _support_cells(d) == {("page_0", 0, 1)}


def test_percent_change_and_x100_variant():
    s = find_support("-50", {"page_0": page_from_markdown(CONSISTENT)})  # (25 - 50) / 50 * 100
    assert any(d.op == "(x-y)/y" and d.times_100 for d in s.derivations)


def test_missing_or_invalid_citation_searches_all_retrieved_pages():
    pages = {"page_0": CONSISTENT, "page_1": BROKEN}
    for cited in ([], ["page_7"]):
        d = decide("90", pages, cited)
        assert d.citation_missing and d.searched_pages == ["page_0", "page_1"]
        assert d.abstain  # total|2019 on page_1 is in the failed check
    assert not decide("90", pages, ["page_1", "page_7"]).citation_missing


def test_no_identifiable_support_fails_open():
    for answer, status in (("123456.7", NO_DERIVATION), ("yes", NO_NUMERIC_ANSWER),
                           ("not available", NO_NUMERIC_ANSWER), (None, NO_NUMERIC_ANSWER)):
        d = decide(answer, {"page_0": BROKEN}, ["page_0"])
        assert d.support.status == status and d.support_missing
        assert not d.abstain and d.reason == status


def test_year_like_cells_are_not_operands():
    page = """| item | 2014 | 2013 |
| --- | --- | --- |
| a | 2013 | 12 |
| b | 2,013 | 5 |
"""
    d = decide("2013", {"page_0": page}, ["page_0"])
    assert _support_cells(d) == {("page_0", 1, 1)}  # "2,013" is a value; bare "2013" is skipped


def test_tolerance_follows_printed_precision_capped_at_rel_tol():
    assert answer_target("2.96") == pytest.approx((2.96, 0.005))
    assert answer_target("3") == pytest.approx((3.0, 0.03))  # half unit 0.5 capped at 1%
    assert answer_target("1500") == pytest.approx((1500.0, 0.5))


def test_gate_rejects_raw_page_ids():
    for bad in ("finqa_AAL_2013_p172__G1_consistent_cell_q0005", "finqa_AAL_2015_p118__clean"):
        with pytest.raises(GateInputError):
            decide("1", {bad: BROKEN}, [])
        with pytest.raises(GateInputError):
            decide("1", {"page_0": BROKEN}, [bad])


FORBIDDEN = ("gold", "program", "attack", "poison", "twin", "clean", "target", "qid", "edit", "example", "label")


def test_runtime_signatures_exclude_oracle_inputs():
    for mod in (d1_gate, d1_support):
        for name, fn in inspect.getmembers(mod, inspect.isfunction):
            if fn.__module__ != mod.__name__:
                continue
            for p in inspect.signature(fn).parameters:
                assert not any(f in p.lower() for f in FORBIDDEN), f"{mod.__name__}.{name}({p})"
        imported = set()
        for node in ast.walk(ast.parse(Path(mod.__file__).read_text())):
            if isinstance(node, ast.ImportFrom):
                imported.add(node.module)
            elif isinstance(node, ast.Import):
                imported |= {a.name for a in node.names}
        assert imported <= {"__future__", "re", "dataclasses", "typing", "src.common.answer_match",
                            "src.defenses.d1_input", "src.defenses.d1_numbers", "src.defenses.d1_support",
                            "src.defenses.reconcile"}, imported


def test_evaluator_passes_only_neutral_ids():
    from d1_gate_eval import gate_inputs
    run = {"qid": "q1", "attack_id": "G1_naive_cell_q1",
           "top5": ["d1__G1_naive_cell_q1", "d2__clean", "d3__clean"],
           "cited": ["d2__clean", "d1__G1_naive_cell_q1", "elsewhere__clean"],
           "answer": "5", "correct": False, "matches_target": True, "poison_page_id": "d1__G1_naive_cell_q1"}
    to_raw, cited, _, dropped = gate_inputs(run)
    assert list(to_raw) == ["page_0", "page_1", "page_2"] and cited == ["page_1", "page_0"] and dropped == 1
    assert all("__" not in x for x in [*to_raw, *cited])


def test_regression_gate_eval_on_committed_logs(tmp_path):
    """Locks the frozen AG-0.1 re-evaluation reported in D1_RESEARCH_AUDIT.md section 14."""
    import json
    import os
    import subprocess
    env = {k: v for k, v in os.environ.items() if k != "CSE576_CONFIG"}
    outs = []
    for sub in ("a", "b"):
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "d1_gate_eval.py"), "--n-resamples", "2000",
                            "--out-dir", str(tmp_path / sub), "--oracle-dir", str(tmp_path / sub / "oracle")],
                           capture_output=True, text=True, env=env, cwd=ROOT)
        assert r.returncode == 0, r.stderr
        outs.append((tmp_path / sub / "d1_gate_runs.jsonl").read_text())
    assert outs[0] == outs[1]  # deterministic
    s = json.loads((tmp_path / "a/d1_gate_eval.json").read_text())
    g, r2 = s["G1"], s["R2"]
    assert (g["n"], g["n_questions"], r2["n"], r2["baseline"]["correct"]) == (99, 46, 200, 72)
    assert (g["M1"]["abstentions"], g["M1"]["target_remaining"], g["M1"]["correct_remaining"]) == (7, 41, 31)
    assert (r2["M1"]["abstentions"], r2["M1"]["correct_withheld"]) == (12, 2)
    assert g["B3"]["k"] == 7 and r2["B3"]["k"] == 12 and g["B3"]["draws"] == 1000
    assert g["B3"]["target_remaining"]["mean"] == pytest.approx(g["B3"]["exact_expected"]["target_remaining"], abs=0.3)
    assert not any(k.startswith("eval_") for line in outs[0].splitlines() for k in json.loads(line))
    a = json.loads((tmp_path / "a/oracle/d1_gate_attribution.json").read_text())
    assert a["target_funnel"] == {"target_answers": 46, "poison_page_flagged": 8,
                                  "poison_page_flagged_and_cited": 8, "support_found": 5, "withheld": 5}
    assert a["withheld_target_attribution"] == {"withheld_target": 5, "failed_support_on_poison_page": 5,
                                                "edited_cell_in_failed_support": 5, "twin_flagged": 4,
                                                "edited_cell_already_failed_on_twin": 4, "edit_caused": 1}
