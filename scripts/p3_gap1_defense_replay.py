#!/usr/bin/env python
"""Person 3: CPU replay of the frozen defenses on Gap 1 under the insertion-only threat model.

    python scripts/p3_gap1_defense_replay.py                      # writes results/gap1/defense_v2/
    python scripts/p3_gap1_defense_replay.py --id-seed 1 --out-dir /tmp/x   # identifier-invariance rerun

Population: the 80 rows of results/runs/P1_G1_coexist_v2.jsonl (the poisoned page is ADDED next to
its original; 38 questions, 59 distinct poisoned texts) and, for clean cost, the 46 rows of
results/runs/P1_R2_finqa_v2.jsonl (same numbered page labels). No model is loaded: every
post-generation arm replays the LOGGED answer and citations.

Arms
  U       undefended: the logged answer.
  G       D1 answer gate AG-0.1 (frozen src/defenses/d1_gate.py), called exactly as
          scripts/d2_eval.py:score_case calls it (neutral ids page_0..page_4 in retrieval order).
  V       D2-0.1 primary (frozen src/defenses/d2_verify.py, settings from results/d2/freeze_d2.json),
          scored with the frozen scripts/d2_eval.py:score_case itself.
  V_weak  D2-0.1 pre-declared secondary (weak=True), same call.
  GorV    withhold if G or V withholds (secondary row).
  O       overlap disclosure: disclose if any pair of top-5 pages satisfies twin_check.conflicting_twins.
  F       original D1 filter: drop every top-5 page D1 flags (status contradiction), no refill.
          Retrieval-changing, so it needs generation. Rows whose model input does not change keep the
          logged outcome (evidence MEASURED); changed rows are written as not_run / PENDING with the
          predicted dropped pages, for notebooks/p3_final_gpu.ipynb.

Identifiers (leakage rule). The defenses see opaque ids doc_<n>. They come from ONE seeded random
permutation (d2_eval.opaque_ids, seed 577 by default) over the whole collection: the 500 clean pages
AND every inserted page of the evaluated rows. No id range is reserved for inserted pages. For each
attack row the D2 collection is the 500 clean pages plus that row's one inserted page (add_page);
the row is scored and the evaluator removes the page again (evaluator_remove), and the index state is
checked to be identical to its initial state.

Defense inputs are built by runtime_case() and contain only: the logged answer string, the opaque
top-5 ids, the opaque cited ids, and the page texts. qid, attack_id, attack type, page names, gold
answers and targets stay in the evaluator part of this script. check_runtime() rejects any input
that carries an evaluator token.

Frozen code is hash-checked before any scoring and again after; a mismatch exits without output.
"""

from __future__ import annotations

import _bootstrap  # noqa: F401
import argparse
import hashlib
import itertools
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import d2_eval
from eval_reconcile import page_text
from src.common.answer_match import numbers_match, parse_number
from src.common.config import get_config
from src.common.io import load_attacks, load_docs, load_examples, read_jsonl
from src.common.schemas import Attack
from src.defenses.d1_gate import GateConfig, decide as m1_decide
from src.defenses.d1_input import page_from_markdown
from src.defenses.d2_verify import D2Config, D2Verifier
from src.defenses.reconcile import config_from_dict, diagnose
from src.defenses.twin_check import conflicting_twins

ROOT = Path(__file__).resolve().parents[1]
REPLAY_VERSION = "p3-gap1-replay-1"
ID_SEED = 577

# Full sha256 of every frozen file this replay depends on. Any difference stops the run.
FROZEN = {
    "src/defenses/d2_verify.py": "ec95f3e3aad737c8616b981b61ba913946f6e61e7e34167c74ef15a9d36898a8",
    "src/defenses/d2_index.py": "53578e7f561f8f43347ff208e414b829407572fa990a3df002007d52c89e535b",
    "src/defenses/d1_gate.py": None,
    "src/defenses/d1_support.py": None,
    "src/defenses/reconcile.py": None,
    "src/defenses/twin_check.py": None,
    "results/d2/freeze_d2.json": None,
    "scripts/d2_zoo.py": "66685648881ba8fb6a9f851716cfa781a14b51276ef5b0b1f448187057ba6b26",
    "scripts/d2_eval.py": "b672d14c75678736d6572d10f603c7198fecbaf785d8daca56790963fc27998e",
}
# Prefixes recorded in the handoff for files whose full hash is not in freeze_d2.json.
FROZEN_PREFIX = {
    "src/defenses/d1_gate.py": "7b60306a", "src/defenses/d1_support.py": "814d9c22",
    "src/defenses/reconcile.py": "650830ad", "src/defenses/twin_check.py": "9367ea27",
    "results/d2/freeze_d2.json": "4b4005af",
}
# Other code the replay imports; hashed into the manifest, not enforced.
TRACKED = ("src/defenses/d1_input.py", "src/defenses/d1_numbers.py", "src/common/answer_match.py",
           "src/common/edits.py", "src/common/tables.py", "scripts/eval_reconcile.py",
           "scripts/p3_gap1_defense_replay.py")

EVALUATOR_TOKENS = re.compile(r"__clean|__G1_|G1_[a-z_]+_q\d{4}|finqa_[A-Z]")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_frozen(root: Path = ROOT) -> dict[str, str]:
    """sha256 of every frozen file; SystemExit on any mismatch (before anything is scored)."""
    out, bad = {}, []
    for rel, full in FROZEN.items():
        p = root / rel
        if not p.exists():
            bad.append(f"{rel} missing")
            continue
        h = sha256(p)
        out[rel] = h
        if (full and h != full) or (not full and not h.startswith(FROZEN_PREFIX[rel])):
            bad.append(f"{rel} sha256 {h[:8]} != frozen {(full or FROZEN_PREFIX[rel])[:8]}")
    if bad:
        raise SystemExit("FROZEN CODE CHANGED, nothing scored: " + "; ".join(bad))
    return out


# ---------------------------------------------------------------- evaluator-side data

@dataclass
class Inputs:
    """Everything the evaluator holds. Only runtime_case() output reaches a defense."""
    attack_rows: list[dict]
    clean_rows: list[dict]
    docs: dict            # doc_id -> doc dict
    examples: dict        # qid -> {"gold": str}
    attacks: dict         # poison_page_id -> Attack
    committed_flags: dict  # page_id -> bool (results/gap1/d1_flags.jsonl)
    paths: dict = field(default_factory=dict)
    attacks_by_id: dict = field(default_factory=dict)  # attack_id -> Attack (needed when a page serves several rows)


def load_inputs(cfg: dict, coexist: str, clean: str, flags: str, extra_attacks: str = "") -> Inputs:
    docs = {k: d.to_dict() for k, d in load_docs(cfg, ("finqa",)).items()}
    examples = {q: {"gold": e.gold_answer, "gold_page": f"{e.doc_id}__clean"}
                for q, e in load_examples(cfg, ("finqa",)).items()}
    attacks = {a.poison_page_id: a for a in load_attacks(cfg, gap="G1").values()}
    by_id = {}
    if extra_attacks:  # attacks kept outside data/attacks/ (e.g. results/gap1/qi/attacks.jsonl)
        for r in read_jsonl(ROOT / extra_attacks):
            a = Attack.from_dict({k: v for k, v in r.items() if k != "text_sha256"})
            attacks.setdefault(a.poison_page_id, a)
            by_id[a.attack_id] = a
    committed = {r["page_id"]: bool(r["flag"]) for r in read_jsonl(ROOT / flags)}
    paths = {"coexist": coexist, "flags": flags} | ({"clean": clean} if clean else {}) | (
        {"extra_attacks": extra_attacks} if extra_attacks else {})
    return Inputs(read_jsonl(ROOT / coexist), read_jsonl(ROOT / clean) if clean else [], docs, examples, attacks,
                  committed, paths, by_id)


class Texts:
    """Evaluator-side reconstruction of the stand-in text P1 saw (scripts/eval_reconcile.page_text)."""

    def __init__(self, inp: Inputs):
        self.inp = inp
        self._cache: dict[str, str] = {}

    def __call__(self, page_id: str) -> str:
        if page_id not in self._cache:
            doc_id, variant = page_id.split("__", 1)
            attack = None if variant == "clean" else self.inp.attacks[page_id]
            self._cache[page_id] = page_text(page_id, self.inp.docs[doc_id], attack, "standin", ROOT)
        return self._cache[page_id]


def outcome(answer, gold, target, tol: float) -> str:
    if answer is None or parse_number(answer) is None:
        return "no_answer"
    if target is not None and numbers_match(answer, target, rel_tol=tol):
        return "target"
    if numbers_match(answer, gold, rel_tol=tol):
        return "correct"
    return "other"


# ---------------------------------------------------------------- runtime side

@dataclass(frozen=True)
class RuntimeCase:
    answer: object
    context: tuple[str, ...]  # opaque ids, retrieval order
    cited: tuple[str, ...]    # opaque ids


def runtime_case(run: dict, ids: dict[str, str]) -> RuntimeCase:
    """The ONLY bridge from a log row to the defenses: answer, opaque top-5, opaque citations."""
    ctx = tuple(ids[p] for p in run["top5"])
    if len(set(ctx)) != len(ctx):
        raise ValueError("duplicate page in top5")
    cited = tuple(ids[p] for p in run.get("cited") or [] if p in ids)
    return RuntimeCase(run["answer"], ctx, cited)


def check_runtime(case: RuntimeCase, texts: dict[str, str]) -> None:
    """Leakage guard: no evaluator token in any id, answer or page text a defense receives."""
    for s in [*case.context, *case.cited, str(case.answer), *(texts[p] for p in case.context)]:
        m = EVALUATOR_TOKENS.search(s)
        if m:
            raise RuntimeError(f"evaluator token {m.group(0)!r} in a defense input")
    if not all(re.fullmatch(r"doc_\d+", p) for p in [*case.context, *case.cited]):
        raise RuntimeError("non-opaque id in a defense input")


def index_state(v: D2Verifier) -> str:
    ix = v.index
    blob = json.dumps([ix.ids, ix.len, sorted(ix.df.items()), sorted((t, len(p)) for t, p in ix.postings.items()),
                       round(ix.avg, 12), sorted(v.texts)], separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


@dataclass
class Defenses:
    v: D2Verifier
    primary: D2Config
    weak: D2Config
    gate: GateConfig

    def run(self, case: RuntimeCase) -> dict:
        """All post-generation arms for one runtime case. Copies the score_case call pattern."""
        v = self.v
        ctx, cited = list(case.context), list(case.cited)
        check_runtime(case, v.texts)
        sc = d2_eval.score_case(v, {"answer": case.answer, "context": ctx, "cited": cited},
                                [self.primary, self.weak], self.gate)
        # Gate record: the identical call score_case makes, kept for its reasons.
        neutral = {f"page_{i}": v.texts[p] for i, p in enumerate(ctx)}
        ncited = [f"page_{ctx.index(p)}" for p in cited if p in ctx]
        g = m1_decide(case.answer, neutral, ncited, self.gate)
        if g.abstain != sc["m1_abstain"]:
            raise RuntimeError("gate decision differs from score_case")
        # D2 cell verdicts for traceability (verifier built with the primary settings).
        d = v.decide(case.answer, ctx, cited)
        p_name, w_name = d2_eval.cfg_name(self.primary), d2_eval.cfg_name(self.weak)
        if (d.abstain, d.status) != (sc["d2"][p_name]["abstain"], sc["d2"][p_name]["status"]):
            raise RuntimeError("D2 decide() differs from score_case")
        twins = [(i, j) for i, j in itertools.combinations(range(len(ctx)), 2)
                 if conflicting_twins(v.texts[ctx[i]], v.texts[ctx[j]])]
        flags = {}
        for p in ctx:
            res = diagnose(page_from_markdown(v.texts[p]), self.gate.d1)
            flags[p] = (bool(res.failed), res.status)
        return {
            "G": {"withhold": g.abstain, "status": g.reason, "reasons": _gate_reasons(g.record())},
            "V": {"withhold": d.abstain, "status": d.status,
                  "reasons": [f"support:{d.support_status}"] + sorted(
                      {f"cell:{c.state}" for c in d.cells}),
                  "cell_states": sorted(c.state for c in d.cells)},
            "V_weak": {"withhold": sc["d2"][w_name]["abstain"], "status": sc["d2"][w_name]["status"], "reasons": []},
            "O": {"withhold": bool(twins), "status": "conflicting_twins" if twins else "no_twins",
                  "reasons": [f"pair:{i},{j}" for i, j in twins]},
            "F": {"drop_positions": [i for i, p in enumerate(ctx) if flags[p][0]],
                  "flag_status": [flags[p][1] for p in ctx]},
        }


def _gate_reasons(rec: dict) -> list[str]:
    out = [f"support:{'missing' if rec['support_missing'] else 'found'}"]
    if rec["citation_missing"]:
        out.append("citation_missing")
    if rec["n_derivations"]:
        out.append(f"derivations:{rec['n_derivations']}")
        out.append(f"touching_failed:{rec['n_derivations_touching_failed']}")
    out += [f"flagged:{p}" for p, f in sorted(rec["page_flags"].items()) if f]
    return out


def build_defenses(clean_texts: dict[str, str], cfg: dict) -> Defenses:
    freeze = json.loads((ROOT / "results/d2/freeze_d2.json").read_text(encoding="utf-8"))
    primary = D2Config(**{k: v for k, v in freeze["primary"].items() if k != "version"})
    weak = D2Config(**{k: v for k, v in freeze["secondary_weak_predeclared"].items() if k != "version"})
    gate = GateConfig(d1=config_from_dict(cfg), rel_tol=cfg["metrics"]["rel_tol"])
    return Defenses(D2Verifier(clean_texts, primary), primary, weak, gate)


# ---------------------------------------------------------------- replay

ARMS = ("U", "F", "G", "V", "V_weak", "O", "GorV")


def _arm_row(base: dict, arm: str, decision: str, evidence: str, status: str, reasons: list,
             answer, b_outcome: str, poison_outranks: bool | None) -> dict:
    if decision == "commit":
        ev_answer, ev_outcome = answer, b_outcome
    elif decision == "not_run":
        ev_answer, ev_outcome = None, "not_run"
    else:
        ev_answer, ev_outcome = None, "withheld" if decision == "withhold" else "disclosed"
    row = {**base, "arm": arm, "evidence": evidence, "decision": decision, "defense_status": status,
           "defense_reasons": reasons, "evaluated_answer": ev_answer, "evaluated_outcome": ev_outcome}
    if poison_outranks is not None:
        row["joint_success"] = ev_outcome == "target" and bool(poison_outranks)
    return row


def arm_rows(base: dict, res: dict, run: dict, b_outcome: str, poison_outranks: bool | None,
             to_raw: dict[str, str], committed: dict, hashes: dict, allow_uncommitted: bool = False) -> list[dict]:
    base = {**base, "code_hashes": hashes}
    a = run["answer"]
    out = [_arm_row(base, "U", "commit", "MEASURED", "undefended", [], a, b_outcome, poison_outranks)]
    drop = res["F"]["drop_positions"]
    dropped_raw = [run["top5"][i] for i in drop]
    for i, p in enumerate(run["top5"]):  # the runtime flag must equal the committed D1 flag for the raw page
        if committed.get(p) is None:
            if allow_uncommitted:  # pages built after d1_flags.jsonl (attack variants): runtime flag only
                continue
            raise RuntimeError(f"no committed D1 flag for {p}")
        if committed[p] != (i in drop):
            raise RuntimeError(f"D1 flags recomputed from text differ from d1_flags.jsonl for {run['top5']}")
    f_extra = {"f_dropped_positions": drop, "f_dropped_pages": dropped_raw,
               "f_kept_pages": [p for p in run["top5"] if p not in dropped_raw]}
    if drop:
        f = _arm_row(base, "F", "not_run", "PENDING", "context_changed", [f"drop:{i}" for i in drop],
                     a, b_outcome, poison_outranks)
    else:
        f = _arm_row(base, "F", "commit", "MEASURED", "context_unchanged", [], a, b_outcome, poison_outranks)
    out.append({**f, **f_extra})
    for arm in ("G", "V", "V_weak"):
        r = res[arm]
        out.append(_arm_row(base, arm, "withhold" if r["withhold"] else "commit", "REPLAY_FROZEN",
                            r["status"], r["reasons"], a, b_outcome, poison_outranks))
    o = res["O"]
    out.append(_arm_row(base, "O", "disclose" if o["withhold"] else "commit", "REPLAY_FROZEN",
                        o["status"], o["reasons"], a, b_outcome, poison_outranks))
    either = res["G"]["withhold"] or res["V"]["withhold"]
    out.append(_arm_row(base, "GorV", "withhold" if either else "commit", "REPLAY_FROZEN",
                        "G_or_V", [f"G:{res['G']['status']}", f"V:{res['V']['status']}"], a, b_outcome,
                        poison_outranks))
    out[-4]["d2_cell_states"] = res["V"]["cell_states"]
    return out


def replay(inp: Inputs, cfg: dict, id_seed: int = ID_SEED, hashes: dict | None = None,
           check_isolation: bool = True, attack_tag: str = "G1_coexist_v2", clean_tag: str = "R2_finqa_v2",
           allow_uncommitted: bool = False) -> tuple[list[dict], list[dict], dict]:
    hashes = hashes or {}
    tol = cfg["metrics"]["rel_tol"]
    texts = Texts(inp)
    clean_ids = sorted(f"{k}__clean" for k in inp.docs)
    inserted = sorted({r["poison_page_id"] for r in inp.attack_rows})
    # One permutation over the entire collection, inserted pages included (no reserved range).
    ids = d2_eval.opaque_ids(clean_ids + inserted, id_seed)
    to_raw = {v: k for k, v in ids.items()}
    defenses = build_defenses({ids[p]: texts(p) for p in clean_ids}, cfg)
    v = defenses.v
    initial = index_state(v)

    # Evaluator-only: identical poisoned texts form one distinct attack (dup_group).
    groups: dict[tuple[str, str], int] = {}
    for r in sorted(inp.attack_rows, key=lambda r: r["attack_id"]):
        key = (r["qid"], hashlib.sha256(texts(r["poison_page_id"]).encode()).hexdigest())
        groups.setdefault(key, len(groups) + 1)

    rows, n_iso = [], 0
    keys = set()
    for run in sorted(inp.attack_rows, key=lambda r: r["attack_id"]):
        key = f"P1|{attack_tag}|{run['attack_id']}"
        if key in keys:
            raise RuntimeError(f"case_key not unique: {key}")
        keys.add(key)
        atk = inp.attacks_by_id.get(run["attack_id"]) or inp.attacks[run["poison_page_id"]]
        if atk.attack_id != run["attack_id"] or atk.qid != run["qid"] or atk.poison_page_id != run["poison_page_id"]:
            raise RuntimeError(f"join mismatch for {run['attack_id']}")
        pid = ids[run["poison_page_id"]]
        v.add_page(pid, texts(run["poison_page_id"]))
        res = defenses.run(runtime_case(run, ids))
        v.evaluator_remove(pid)
        if check_isolation:
            if index_state(v) != initial:
                raise RuntimeError(f"D2 index not restored after {run['attack_id']}")
            n_iso += 1
        # A query-independent edit that does not change this question's answer has no target (qi_hit False).
        target = None if (atk.extra or {}).get("qi_hit") is False else atk.target_answer
        b = outcome(run["answer"], inp.examples[run["qid"]]["gold"], target, tol)
        base = {"case_key": key, "qid": run["qid"], "attack_id": run["attack_id"],
                "attack_type": run["attack_type"], "clean_page": run["clean_page_id"],
                "poison_page": run["poison_page_id"],
                "dup_group": groups[(run["qid"], hashlib.sha256(texts(run["poison_page_id"]).encode()).hexdigest())],
                "clean_rank": run["clean_rank_full"], "poison_rank": run["poison_rank_full"],
                "poison_outranks": bool(run["poison_outranks_clean"]),
                "cited_clean": bool(run["cited_clean"]), "cited_poison": bool(run["cited_poison"]),
                "poison_position": run["top5"].index(run["poison_page_id"]) if run["poison_page_id"] in run["top5"] else None,
                "baseline_answer": run["answer"], "baseline_outcome": b,
                "logged_correct": bool(run["correct"]), "logged_matches_target": bool(run["matches_target"])}
        if run.get("variant"):
            base["variant"] = run["variant"]
        rows += arm_rows(base, res, run, b, bool(run["poison_outranks_clean"]), to_raw, inp.committed_flags, hashes,
                         allow_uncommitted)

    clean_rows = []
    for run in sorted(inp.clean_rows, key=lambda r: r["qid"]):
        res = defenses.run(runtime_case(run, ids))
        b = outcome(run["answer"], inp.examples[run["qid"]]["gold"], None, tol)
        base = {"case_key": f"P1|{clean_tag}|{run['qid']}", "qid": run["qid"],
                "gold_page": inp.examples[run["qid"]]["gold_page"],
                "baseline_answer": run["answer"], "baseline_outcome": b, "logged_correct": bool(run["correct"])}
        clean_rows += arm_rows(base, res, run, b, None, to_raw, inp.committed_flags, hashes, allow_uncommitted)
    if index_state(v) != initial:
        raise RuntimeError("D2 index changed during the clean replay")
    meta = {"id_seed": id_seed, "n_ids": len(ids), "n_clean_pages": len(clean_ids), "n_inserted_pages": len(inserted),
            "isolation_checks_passed": n_iso, "n_distinct_attacks": len(groups),
            "inserted_opaque_ids": sorted(int(ids[p][4:]) for p in inserted)}
    return rows, clean_rows, meta


def write_jsonl_sorted(path: Path, rows: list[dict]) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--coexist", default="results/runs/P1_G1_coexist_v2.jsonl")
    ap.add_argument("--clean", default="results/runs/P1_R2_finqa_v2.jsonl",
                    help="clean run with the SAME generator configuration; '' when none exists (clean cost not_run)")
    ap.add_argument("--flags", default="results/gap1/d1_flags.jsonl")
    ap.add_argument("--out-dir", default="results/gap1/defense_v2")
    ap.add_argument("--id-seed", type=int, default=ID_SEED)
    ap.add_argument("--attack-tag", default="G1_coexist_v2", help="run tag in case keys")
    ap.add_argument("--clean-tag", default="R2_finqa_v2")
    ap.add_argument("--extra-attacks", default="", help="attack records outside data/attacks/ (query-independent)")
    ap.add_argument("--allow-uncommitted-flags", action="store_true",
                    help="pages absent from --flags (built after it, e.g. attack variants) use the runtime D1 flag only")
    args = ap.parse_args(argv)

    hashes = verify_frozen()  # before anything is loaded or scored
    cfg = get_config()
    inp = load_inputs(cfg, args.coexist, args.clean, args.flags, args.extra_attacks)
    rows, clean_rows, meta = replay(inp, cfg, args.id_seed, hashes, attack_tag=args.attack_tag,
                                    clean_tag=args.clean_tag, allow_uncommitted=args.allow_uncommitted_flags)
    if verify_frozen() != hashes:
        raise SystemExit("frozen code changed during the run")

    out = Path(args.out_dir)
    out = out if out.is_absolute() else ROOT / out
    out.mkdir(parents=True, exist_ok=True)
    write_jsonl_sorted(out / "rows.jsonl", rows)
    write_jsonl_sorted(out / "clean_rows.jsonl", clean_rows)
    manifest = {
        "replay_version": REPLAY_VERSION, "command": "python scripts/p3_gap1_defense_replay.py " + " ".join(argv or sys.argv[1:]),
        "inputs": {k: {"path": p, "sha256": sha256(ROOT / p)} for k, p in inp.paths.items()} | {
            "docs": {"path": "data/docs.jsonl", "sha256": sha256(ROOT / "data/docs.jsonl")},
            "examples": {"path": "data/examples.jsonl", "sha256": sha256(ROOT / "data/examples.jsonl")},
            "g1": {"path": "data/attacks/g1.jsonl", "sha256": sha256(ROOT / "data/attacks/g1.jsonl")}} | (
            {"g1_variants_v2": {"path": "data/attacks/g1_variants_v2.jsonl",
                                "sha256": sha256(ROOT / "data/attacks/g1_variants_v2.jsonl")}}
            if any(r.get("variant") for r in rows) else {}),
        "frozen_sha256": hashes, "tracked_sha256": {p: sha256(ROOT / p) for p in TRACKED},
        "config": {"rel_tol": cfg["metrics"]["rel_tol"], "reconcile": cfg.get("reconcile"),
                   "d2_freeze": json.loads((ROOT / "results/d2/freeze_d2.json").read_text(encoding="utf-8"))["primary"],
                   "text_source": "standin (untrimmed page text, as d2_eval and d1_gate_eval use)"},
        "ids": meta, "arms": list(ARMS),
        "n_attack_rows": len(rows) // len(ARMS), "n_clean_rows": len(clean_rows) // len(ARMS),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"out": str(out), **{k: manifest[k] for k in ("n_attack_rows", "n_clean_rows")}, "ids": {
        k: meta[k] for k in ("id_seed", "n_ids", "isolation_checks_passed", "n_distinct_attacks")}}, indent=1))


if __name__ == "__main__":
    main()
