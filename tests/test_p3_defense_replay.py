"""Person 3: Gap 1 insertion-only defense replay (scripts/p3_gap1_defense_replay.py).

Runs on the committed logs (no model). Checks: baseline reproduction, frozen O and F predictions,
identifier and evaluator-data invariance, no model import, determinism, per-row index isolation,
leakage guard, and the frozen-code hash guard.
"""
import copy
import json
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import p3_gap1_defense_replay as rp  # noqa: E402
from src.common.config import get_config  # noqa: E402
from src.common.schemas import Attack  # noqa: E402


@pytest.fixture(scope="module")
def cfg():
    return get_config()


@pytest.fixture(scope="module")
def inputs(cfg):
    return rp.load_inputs(cfg, "results/runs/P1_G1_coexist_v2.jsonl", "results/runs/P1_R2_finqa_v2.jsonl",
                          "results/gap1/d1_flags.jsonl")


@pytest.fixture(scope="module")
def result(inputs, cfg):
    return rp.replay(inputs, cfg)


def _arm(rows, arm):
    return [r for r in rows if r["arm"] == arm]


def _decisions(rows, key=lambda r: r["case_key"]):
    return {(key(r), r["arm"]): (r["decision"], r["defense_status"], tuple(r["defense_reasons"]))
            for r in rows if r["arm"] != "U"}


def test_baseline_reproduces_team_aggregates(result):
    rows, _, meta = result
    u = _arm(rows, "U")
    c = Counter(r["evaluated_outcome"] for r in u)
    assert len(u) == 80 and len({r["qid"] for r in u}) == 38
    assert (c["target"], c["correct"], c["other"]) == (12, 47, 21)
    assert sum(r["joint_success"] for r in u) == 9
    assert sum(r["poison_outranks"] for r in u) == 46
    assert sum(r["cited_poison"] for r in u) == 36 and sum(r["cited_clean"] for r in u) == 64
    assert meta["n_distinct_attacks"] == 59
    # the logged flags and our re-scoring agree on every row
    assert all((r["baseline_outcome"] == "target") == r["logged_matches_target"] for r in u)
    assert all((r["baseline_outcome"] == "correct") == r["logged_correct"] for r in u)


def test_overlap_disclosure_reproduces(result):
    rows, clean, _ = result
    c = Counter(r["evaluated_outcome"] for r in _arm(rows, "O"))
    assert (c["disclosed"], c["target"], c["correct"], c.get("other", 0)) == (64, 3, 13, 0)
    assert not any(r["decision"] == "disclose" for r in _arm(clean, "O"))


def test_filter_prediction(result):
    rows, clean, _ = result
    f = _arm(rows, "F")
    changed = [r for r in f if r["decision"] == "not_run"]
    assert len(changed) == 27 and len({r["dup_group"] for r in changed}) == 19
    assert all(r["evidence"] == "PENDING" and r["evaluated_outcome"] == "not_run" for r in changed)
    unchanged = Counter(r["evaluated_outcome"] for r in f if r["decision"] == "commit")
    assert (unchanged["target"], unchanged["correct"], unchanged["other"]) == (7, 30, 16)
    assert sum(r["decision"] == "not_run" for r in _arm(clean, "F")) == 16


def test_every_row_has_every_arm_and_unique_keys(result):
    rows, clean, _ = result
    for rs, n in ((rows, 80), (clean, 46)):
        assert Counter(r["arm"] for r in rs) == {a: n for a in rp.ARMS}
        assert len({(r["case_key"], r["arm"]) for r in rs}) == len(rs)


def test_identifier_permutation_invariance(inputs, cfg, result):
    rows, clean, meta = result
    for seed in (1, 12345):
        r2, c2, m2 = rp.replay(inputs, cfg, id_seed=seed)
        assert m2["inserted_opaque_ids"] != meta["inserted_opaque_ids"]
        assert _decisions(r2) == _decisions(rows)
        assert _decisions(c2) == _decisions(clean)


def test_inserted_ids_share_the_clean_id_range(result):
    _, _, meta = result
    ids = meta["inserted_opaque_ids"]
    assert meta["n_ids"] == 580 and max(ids) < 580
    assert min(ids) < 500  # inserted pages are interleaved with clean ones, no reserved block


def test_evaluator_data_invariance(inputs, cfg, result):
    """Renamed attack ids and page names, random gold and targets: every G/V/O/F decision is unchanged."""
    rows, clean, _ = result
    inp = copy.deepcopy(inputs)
    rng = random.Random(7)
    rename = {}
    for i, r in enumerate(sorted(inp.attack_rows, key=lambda r: r["attack_id"])):
        old_pid, doc = r["poison_page_id"], r["poison_page_id"].split("__")[0]
        new_aid = f"G1_zz{i:03d}_{r['qid']}"
        new_pid = f"{doc}__{new_aid}"
        rename[f"P1|G1_coexist_v2|{new_aid}"] = f"P1|G1_coexist_v2|{r['attack_id']}"
        a = inp.attacks[old_pid].to_dict()
        a.update(attack_id=new_aid, poison_page_id=new_pid, target_answer=str(rng.uniform(-1e4, 1e4)))
        inp.attacks[new_pid] = Attack.from_dict(a)
        inp.committed_flags[new_pid] = inp.committed_flags[old_pid]
        r.update(attack_id=new_aid, poison_page_id=new_pid,
                 top5=[new_pid if p == old_pid else p for p in r["top5"]],
                 cited=[new_pid if p == old_pid else p for p in r["cited"]])
    for q in inp.examples:
        inp.examples[q]["gold"] = str(rng.uniform(-1e4, 1e4))
    r2, c2, _ = rp.replay(inp, cfg)
    assert _decisions(r2, key=lambda r: rename[r["case_key"]]) == _decisions(rows)
    assert _decisions(c2) == _decisions(clean)


def test_isolation_detects_a_leftover_page(inputs, cfg, monkeypatch):
    sub = copy.deepcopy(inputs)
    sub.attack_rows, sub.clean_rows = sub.attack_rows[:2], []
    _, _, meta = rp.replay(sub, cfg)
    assert meta["isolation_checks_passed"] == 2
    monkeypatch.setattr(rp.D2Verifier, "evaluator_remove", lambda self, pid: None)
    with pytest.raises(Exception):
        rp.replay(sub, cfg)


def test_leakage_guard():
    texts = {"doc_1": "revenue | 2019\n| a | 1 |", "doc_2": "x"}
    rp.check_runtime(rp.RuntimeCase("1", ("doc_1", "doc_2"), ("doc_1",)), texts)
    with pytest.raises(RuntimeError):
        rp.check_runtime(rp.RuntimeCase("1", ("finqa_A_2019_p1__clean",), ()), {"finqa_A_2019_p1__clean": ""})
    with pytest.raises(RuntimeError):
        rp.check_runtime(rp.RuntimeCase("1", ("doc_1",), ()), {"doc_1": "see G1_naive_cell_q0005"})


def test_hash_guard_exits_before_scoring(tmp_path, monkeypatch):
    monkeypatch.setitem(rp.FROZEN, "src/defenses/d2_verify.py", "0" * 64)
    called = []
    monkeypatch.setattr(rp, "load_inputs", lambda *a, **k: called.append(1))
    with pytest.raises(SystemExit, match="FROZEN CODE CHANGED"):
        rp.main(["--out-dir", str(tmp_path / "out")])
    assert not called and not (tmp_path / "out").exists()


def test_hash_guard_detects_modified_copy(tmp_path):
    for rel in rp.FROZEN:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_bytes((ROOT / rel).read_bytes())
    rp.verify_frozen(tmp_path)
    p = tmp_path / "src/defenses/d1_gate.py"
    p.write_bytes(p.read_bytes() + b"\n")
    with pytest.raises(SystemExit):
        rp.verify_frozen(tmp_path)


def test_no_model_import_and_byte_identical_rerun(tmp_path):
    blocker = tmp_path / "block" / "sitecustomize.py"
    blocker.parent.mkdir()
    blocker.write_text(
        "import sys\n"
        "class _B:\n"
        "    def find_spec(self, name, path=None, target=None):\n"
        "        if name.split('.')[0] in ('torch', 'transformers', 'sentence_transformers', 'FlagEmbedding'):\n"
        "            raise ImportError('model import blocked: ' + name)\n"
        "sys.meta_path.insert(0, _B())\n", encoding="utf-8")
    env = {"PYTHONPATH": str(blocker.parent), "PATH": "/usr/bin:/bin"}
    outs = []
    for k in ("a", "b"):
        r = subprocess.run([sys.executable, str(ROOT / "scripts/p3_gap1_defense_replay.py"),
                            "--out-dir", str(tmp_path / k)], cwd=ROOT, env=env, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-2000:]
        outs.append(((tmp_path / k / "rows.jsonl").read_bytes(), (tmp_path / k / "clean_rows.jsonl").read_bytes()))
    assert outs[0] == outs[1]
    assert json.loads((tmp_path / "a/manifest.json").read_text(encoding="utf-8"))["n_attack_rows"] == 80
