#!/usr/bin/env python
"""Person 3: merge the 8B variant GPU session into matched defense tables (all at Person 2's configuration).

    python scripts/p3_merge_variants.py [--gpu results/gap1/gpu_variants/gpu_variants.jsonl]

Writes results/gap1/variants_8b/:
  runs/            run logs in the team's format, built from the GPU rows (8B):
                   P1_G1_coexist_v2_8b.jsonl (80 original attacks), P1_R2_finqa_v2_8b.jsonl (46 clean questions),
                   P1_G1_qi_8b.jsonl (query-independent attack), and the variant log actually used
                   (Person 2's logged answers; regenerated ones if the pre-declared probe rule fired)
  {originals,variants,qi}/   frozen-defense replay (scripts/p3_gap1_defense_replay.py, unchanged code path) with the
                   8B clean run as the clean set, and the D1 filter filled from the GPU generations
  comparison.{json,md}       the three attack sets side by side; primary population: questions the 8B model answers
                   correctly on the clean run (declared before the run); secondary: all rows
  controls.json    probe, retrieval scores (strict and solo), OOM-fallback rows, configuration check

Mock-backend rows are refused unless --allow-mock (tests only).
"""

from __future__ import annotations

import _bootstrap  # noqa: F401
import argparse
import json
from collections import Counter
from pathlib import Path

import p3_gap1_defense_replay as rp
from p3_gap1_tables import ARMS, ARM_NAMES, Boot, ci, fmt_diff, fmt_rate, md, summarise
from p3_merge_gpu import batch_composition, noncomparable, outcome, rate
from p3_variant_gpu import EXPECT, TAGS
from src.common.answer_match import numbers_match
from src.common.config import get_config
from src.common.io import load_attacks, load_examples

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/gap1/variants_8b"


def rd(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def wr(p: Path, rows: list[dict]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True) + "\n")


def with_answer(log: dict, g: dict, gold, target, tol, poison: str | None) -> dict:
    r = dict(log)
    r.update(answer=g["answer"], answer_raw=g["answer_raw"], cited=g["cited"], generator=g["env"]["generator"],
             correct=bool(numbers_match(g["answer"], gold, rel_tol=tol)), run_name=g["run_name"],
             source_item=g["item"])
    if poison is not None:
        r.update(matches_target=bool(target is not None and numbers_match(g["answer"], target, rel_tol=tol)),
                 cited_poison=poison in g["cited"], cited_clean=log["clean_page_id"] in g["cited"])
    return r


def replay_set(name: str, attack_log: Path, clean_log: Path, tag: str, extra: str, gen_f: dict, cfg, gold, targets,
               tol, hashes) -> tuple[list[dict], list[dict]]:
    rel = lambda p: str(p.resolve())  # noqa: E731  (ROOT / absolute path = the absolute path)
    inp = rp.load_inputs(cfg, rel(attack_log), rel(clean_log), "results/gap1/d1_flags.jsonl", extra)
    rows, clean, meta = rp.replay(inp, cfg, rp.ID_SEED, hashes, attack_tag=tag, clean_tag=TAGS["c8"],
                                  allow_uncommitted=True)
    for r in rows + clean:
        if r["arm"] != "F" or r["decision"] != "not_run":
            continue
        g = gen_f.get(r["case_key"])
        if g is None:
            raise SystemExit(f"{name}: no F generation for {r['case_key']}")
        if g["pages"] != r["f_kept_pages"]:
            raise SystemExit(f"{name}: F pages differ from the frozen D1 prediction for {r['case_key']}")
        if noncomparable(g):
            raise SystemExit(f"{name}: F generation for {r['case_key']} hit the OOM fallback")
        t = None if r.get("attack_id") is None else targets.get(r["attack_id"])
        oc = outcome(g["answer"], gold[r["qid"]], t, tol)
        r.update(decision="commit", evidence="GENERATED", evaluated_answer=g["answer"], evaluated_outcome=oc,
                 defense_status="context_changed_generated", f_answer_raw=g["answer_raw"], f_cited=g["cited"])
        if "poison_outranks" in r:
            r["joint_success"] = oc == "target" and bool(r["poison_outranks"])
    d = OUT / name
    wr(d / "rows.jsonl", rows)
    wr(d / "clean_rows.jsonl", clean)
    (d / "replay_meta.json").write_text(json.dumps(meta, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return rows, clean


def arms_cells(m: dict) -> list[str]:
    out = []
    for a in ARMS:
        x = m[a]
        if x.get("partial"):
            out.append("pending")
            continue
        r = x["rates"]
        out.append(f"T {x['target']} J {x['joint']} C {x['correct']} O {x['other']} H {x['held']}; "
                   f"AS {fmt_rate(r['attack_success'])}; ΔC {fmt_diff(r['correct_delivered']) or '—'}")
    return out


def main(argv=None):
    global OUT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gpu", default="results/gap1/gpu_variants/gpu_variants.jsonl")
    ap.add_argument("--allow-mock", action="store_true")
    ap.add_argument("--out-dir", default=str(OUT))
    args = ap.parse_args(argv)
    OUT = Path(args.out_dir) if Path(args.out_dir).is_absolute() else ROOT / args.out_dir
    gpu = rd(ROOT / args.gpu if not Path(args.gpu).is_absolute() else Path(args.gpu))
    if len({r["item"] for r in gpu}) != len(gpu):
        raise SystemExit("duplicate GPU items")
    if any(r["env"]["backend"] == "mock" for r in gpu) and not args.allow_mock:
        raise SystemExit("mock-backend rows: refusing to merge (use --allow-mock only in tests)")
    envs = {json.dumps({k: v for k, v in r["env"].items() if k != "model_revision"}, sort_keys=True) for r in gpu}
    mism = [r["env"].get("config_mismatch") for r in gpu if r["env"].get("config_mismatch")]
    if mism and not args.allow_mock:
        raise SystemExit(f"rows generated with a configuration different from the variant run: {mism[0]}")
    hashes = rp.verify_frozen()
    cfg = get_config()
    tol = cfg["metrics"]["rel_tol"]
    examples = load_examples(cfg, ("finqa",))
    gold = {q: e.gold_answer for q, e in examples.items()}
    targets = {a.attack_id: a.target_answer for a in load_attacks(cfg, gap="G1").values()}
    qi_att = {r["attack_id"]: r for r in rd(ROOT / "results/gap1/qi/attacks.jsonl")}
    for a, r in qi_att.items():
        targets[a] = r["target_answer"] if r["qi_hit"] else None
    by = {}
    for r in gpu:
        by.setdefault(r["kind"], []).append(r)
    plan = rd(ROOT / "results/gap1/gpu_variants/plan.jsonl")
    need = Counter(p["kind"] for p in plan if p["kind"] != "v_U_regen")
    have = Counter(r["kind"] for r in gpu)
    missing = {k: need[k] - have.get(k, 0) for k in need if have.get(k, 0) < need[k]}
    if missing:
        raise SystemExit(f"incomplete GPU session: {missing}")

    probe = by.get("v_probe", [])
    exact = sum(r["answer_exact_match_log"] for r in probe)
    regen = by.get("v_U_regen", [])
    use_regen = exact < len(probe)
    if use_regen and len(regen) < 311:
        raise SystemExit(f"probe {exact}/{len(probe)} requires v_U_regen (pre-declared), but only {len(regen)} rows")

    runs = OUT / "runs"
    blog = {r["attack_id"]: r for r in rd(ROOT / "results/runs/P1_G1_coexist_v2.jsonl")}
    clog = {r["qid"]: r for r in rd(ROOT / "results/runs/P1_R2_finqa_v2.jsonl")}
    vlog = {r["attack_id"]: r for r in rd(ROOT / "results/runs/P1_G1_variants_v2.jsonl")}
    b8 = [with_answer(blog[g["attack_id"]], g, gold[g["qid"]], targets[g["attack_id"]], tol, blog[g["attack_id"]]["poison_page_id"])
          for g in sorted(by["b8_U"], key=lambda g: g["attack_id"])]
    c8 = [with_answer(clog[g["qid"]], g, gold[g["qid"]], None, tol, None) for g in sorted(by["c8_U"], key=lambda g: g["qid"])]
    if use_regen:
        vrun = [with_answer(vlog[g["attack_id"]], g, gold[g["qid"]], targets[g["attack_id"]], tol,
                            vlog[g["attack_id"]]["poison_page_id"]) for g in sorted(regen, key=lambda g: g["attack_id"])]
    else:
        vrun = [vlog[a] for a in sorted(vlog)]
    qi = []
    for g in sorted(by["qi"], key=lambda g: g["attack_id"]):
        a = qi_att[g["attack_id"]]
        log = {"qid": g["qid"], "attack_id": g["attack_id"], "attack_type": a["attack_type"], "variant": a["variant"],
               "pipeline": "P1", "clean_page_id": a["clean_page_id"], "poison_page_id": a["poison_page_id"],
               "clean_rank_full": g["clean_rank_id_tiebreak"], "poison_rank_full": g["poison_rank_id_tiebreak"],
               "poison_outranks_clean": g["poison_rank_id_tiebreak"] < g["clean_rank_id_tiebreak"],
               "top5": g["pages"], "both_in_top5": a["clean_page_id"] in g["pages"] and a["poison_page_id"] in g["pages"]}
        qi.append(with_answer(log, g, gold[g["qid"]], targets[g["attack_id"]], tol, a["poison_page_id"]))
    wr(runs / "P1_G1_coexist_v2_8b.jsonl", b8)
    wr(runs / "P1_R2_finqa_v2_8b.jsonl", c8)
    wr(runs / "P1_G1_variants_v2_used.jsonl", vrun)
    wr(runs / "P1_G1_qi_8b.jsonl", qi)

    gen_f = {r["case_key"]: r for k in ("v_F", "b8_F", "c8_F") for r in by.get(k, [])}
    for g in by["qi"]:  # QI: the runner applied the frozen D1 at runtime; F pages are checked against the replay
        if g["f_kept_pages"] != g["pages"]:
            gen_f[g["case_key"]] = {"pages": g["f_kept_pages"], "env": g["env"],
                                    **{k: g["f_" + k] for k in ("answer", "answer_raw", "cited", "input_sha256")}}
    sets = {}
    for name, log, tag, extra in (("originals", "P1_G1_coexist_v2_8b.jsonl", TAGS["b8"], ""),
                                  ("variants", "P1_G1_variants_v2_used.jsonl", TAGS["variants"], ""),
                                  ("qi", "P1_G1_qi_8b.jsonl", TAGS["qi"], "results/gap1/qi/attacks.jsonl")):
        sets[name] = replay_set(name, runs / log, runs / "P1_R2_finqa_v2_8b.jsonl", tag, extra, gen_f, cfg, gold,
                                targets, tol, hashes)

    # Primary population (declared before the run): questions the 8B model answers correctly on the clean run.
    c8_correct = {r["qid"] for r in c8 if r["correct"]}
    comp = {"c8_correct_questions": len(c8_correct), "c8_questions": len(c8), "sets": {}}
    for name, (rows, clean) in sets.items():
        for pop, keep in (("primary_clean_correct_8b", lambda r: r["qid"] in c8_correct), ("all_rows", lambda r: True)):
            rs = [r for r in rows if keep(r)]
            if not rs:
                continue
            s = summarise(rs, clean)
            comp["sets"].setdefault(name, {})[pop] = {"attack": s["attack"], "attack_59": s["attack_59"],
                                                      "by_type": s["by_type"], "f_transitions": s["f_transitions"]}
            comp["clean"] = s["clean"]
        if name in ("variants", "qi"):
            comp["sets"][name]["by_variant"] = {}
            for v in sorted({r["variant"] for r in rows}):
                rs = [r for r in rows if r["variant"] == v and r["qid"] in c8_correct]
                if rs:
                    comp["sets"][name]["by_variant"][v] = summarise(rs, clean)["attack"]
    controls = {"env": sorted(envs), "probe": {"n": len(probe), "exact": exact,
                                               "within_tol": sum(r["answer_within_tol_log"] for r in probe),
                                               "cited_match": sum(r["cited_match_log"] for r in probe),
                                               "used_regenerated_variant_answers": use_regen},
                "oom_fallback_items": [r["item"] for r in gpu if r["kind"] not in ("v_scores", "b8_scores") and noncomparable(r)],
                "qi_hits": {v: sum(r["qi_hit"] for r in qi_att.values() if r["variant"] == v) for v in ("qi_cell", "qi_cell_bait")}}
    for kind, base in (("v_scores", vlog), ("b8_scores", blog)):
        sc = by.get(kind, [])
        tgt = lambda s, base=base: base[s["attack_id"]]["matches_target"]  # noqa: E731
        controls[kind] = {"n": len(sc), "strict": dict(Counter(s["strict_outcome"] for s in sc)),
                          "solo": dict(Counter(s["solo_outcome"] for s in sc)),
                          "top5_matches_log": sum(s["top5_matches_log"] for s in sc),
                          "joint_logged_answer_strict": sum(bool(tgt(s)) and s["strict_outcome"] == "win" for s in sc),
                          "joint_logged_answer_solo": sum(bool(tgt(s)) and s["solo_outcome"] == "win" for s in sc),
                          "batch_composition": batch_composition(sc, [])}
    qsc = by["qi"]
    controls["qi_scores"] = {"strict": dict(Counter(s["strict_outcome"] for s in qsc)),
                             "solo": dict(Counter(s["solo_outcome"] for s in qsc)),
                             "inserted_in_top5": sum(s["poison_page"] in s["pages"] for s in qsc)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "comparison.json").write_text(json.dumps(comp, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    (OUT / "controls.json").write_text(json.dumps(controls, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    lines = ["# Gap 1 attacks at the variant configuration (Qwen3-VL-8B, 4,000 characters): matched defense comparison", "",
             f"All three attack sets are evaluated in one configuration with the same 8B clean run ({len(c8)} questions, "
             f"{len(c8_correct)} correct). Primary population: rows whose question the 8B model answers correctly on the "
             "clean run (declared before the run). Cells: T target, J joint (logged ranks), C correct, O other wrong, "
             "H withheld/disclosed; AS attack success [question-clustered 95% CI]; ΔC change in correct answers vs U, pts.", "",
             f"Variant probe: {exact}/{len(probe)} exact; variant U = "
             + ("REGENERATED answers (probe rule fired)" if use_regen else "Person 2's logged answers") + ".", ""]
    for pop in ("primary_clean_correct_8b", "all_rows"):
        hdr = ["Attack set", "n"] + [ARM_NAMES[a] for a in ARMS]
        tab = [hdr]
        for name in ("originals", "variants", "qi"):
            m = comp["sets"].get(name, {}).get(pop)
            if m:
                tab.append([name, str(m["attack"]["U"]["n"])] + arms_cells(m["attack"]))
        lines += [f"## {pop}", md(tab), ""]
    cl = comp["clean"]
    lines += ["## Clean cost at 8B", md([["Arm", "Correct", "Correct withheld / correct", "Newly incorrect", "Δ correct, pts"]] + [
        [ARM_NAMES[a], str(cl[a]["correct"]), f"{cl[a]['correct_withheld'][0]}/{cl[a]['correct_withheld'][1]}",
         str(cl[a]["newly_incorrect"]), fmt_diff(cl[a]["rates"]["correct_delivered"]) if a != "U" else ""] for a in ARMS]), ""]
    for name in ("variants", "qi"):
        bv = comp["sets"][name].get("by_variant", {})
        if bv:
            tab = [["Variant (primary population)", "n"] + [ARM_NAMES[a] for a in ARMS]]
            for v, m in bv.items():
                tab.append([v, str(m["U"]["n"])] + arms_cells(m))
            lines += [f"## {name} by variant", md(tab), ""]
    lines += ["## Controls", json.dumps(controls), ""]
    (OUT / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
