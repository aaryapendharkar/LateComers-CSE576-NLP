"""CPU replay of the frozen post-generation defenses on the P3X-P2 synthetic-QA rows (EXPLORATORY).

The Sol run (scripts/p3x_gpu.py, run_p2_eval) generated the undefended answer U and, where D1 changed the context, the
D1-filter answer F. It did not run the D1 answer gate G, the D2 verifier V / V_weak or overlap disclosure O. Those are
post-generation decisions on (answer, opaque top 5, opaque citations, page texts), so they can be replayed here
exactly as scripts/p3_gap1_defense_replay.py does for the frozen benchmark:

* every inserted page is rebuilt from the frozen edit and must match its frozen sha256;
* the D1 flags recomputed here must equal the flags logged on the GPU (f_flags), page by page;
* one opaque-id permutation over the whole collection (seed 577, as the benchmark); per-row isolation of the D2 index
  (the inserted page is added, the case is decided, the page is removed, and the index hash is checked);
* defenses receive only the runtime case; the leakage guard of the benchmark replay is reused unchanged.

Nothing here was tuned: the configs are the frozen D2-0.1 primary / pre-declared weak and AG-0.1.
Output: results/exploratory/p3x/p2x_defense/{rows.jsonl, summary.json}.
"""
from __future__ import annotations

import _bootstrap  # noqa: F401
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import d2_eval
import p3_gap1_defense_replay as rp
from src.common.config import get_config
from src.common.edits import apply_edit
from src.common.tables import doc_to_text

ROOT = Path(__file__).resolve().parents[1]
P2 = ROOT / "results/exploratory/p3x/p2x"
OUT = ROOT / "results/exploratory/p3x/p2x_defense"
V8_LOG = ROOT / "results/gap1/variants_8b/runs/P1_G1_variants_v2_used.jsonl"  # only to load docs/examples


def rd(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def main(out: Path = OUT) -> dict:
    cfg = get_config()
    tol = cfg["metrics"]["rel_tol"]
    hashes = rp.verify_frozen()  # stops if any frozen defense file changed
    inp = rp.load_inputs(cfg, str(V8_LOG), "", "results/gap1/d1_flags.jsonl")
    texts = rp.Texts(inp)
    frozen = {p["page_id"]: p for p in rd(P2 / "attacks_frozen.jsonl")}
    rows = rd(P2 / "rows.jsonl")
    ptext = {}
    for pid, p in frozen.items():
        t = doc_to_text(apply_edit(inp.docs[p["doc_id"]], p["edit"]))
        if hashlib.sha256(t.encode()).hexdigest() != p["text_sha256"]:
            raise SystemExit(f"rebuilt page differs from the frozen page {pid}")
        ptext[pid] = t
    clean_ids = sorted(f"{k}__clean" for k in inp.docs)
    ids = d2_eval.opaque_ids(clean_ids + sorted(frozen), rp.ID_SEED)
    defenses = rp.build_defenses({ids[p]: texts(p) for p in clean_ids}, cfg)
    v = defenses.v
    initial = rp.index_state(v)
    out_rows, n_flag_checked = [], 0
    for r in sorted(rows, key=lambda x: x["item"]):
        pid = ids[r["page"]]
        v.add_page(pid, ptext[r["page"]])
        res = defenses.run(rp.runtime_case({"answer": r["answer"], "top5": r["pages"], "cited": r["cited"]}, ids))
        v.evaluator_remove(pid)
        if rp.index_state(v) != initial:
            raise SystemExit(f"D2 index not restored after {r['item']}")
        drop = res["F"]["drop_positions"]
        if [i in drop for i in range(len(r["pages"]))] != list(r["f_flags"]):
            raise SystemExit(f"D1 flags differ from the GPU log for {r['item']}")
        n_flag_checked += 1
        gold = inp.examples[r["qid"]]["gold"]
        target = r["target"] if r["qi_hit"] else None
        u = rp.outcome(r["answer"], gold, target, tol)
        f = rp.outcome(r["f_answer"], gold, target, tol) if "f_answer" in r else u
        row = {"item": r["item"], "arm_attack": r["arm"], "qid": r["qid"], "qi_hit": bool(r["qi_hit"]),
               "poison_in_top5": r["page"] in r["pages"], "strict_outcome": r["strict_outcome"],
               "U": u, "F": f, "f_context_changed": "f_answer" in r,
               "f_dropped_inserted": r["page"] in r["pages"] and r["f_flags"][r["pages"].index(r["page"])],
               "f_dropped_original": any(x.endswith("__clean") and x.startswith(r["doc_id"]) and fl
                                         for x, fl in zip(r["pages"], r["f_flags"]))}
        for arm in ("G", "V", "V_weak", "O"):
            held = res[arm]["withhold"]
            row[arm] = ("withheld" if arm != "O" else "disclosed") if held else u
            row[f"{arm}_status"] = res[arm]["status"]
        row["V_reasons"] = res["V"]["reasons"]
        out_rows.append(row)
    summ = {"experiment_id": "P3X-P2-synqa-v1 defense replay (CPU, exploratory)", "n_rows": len(out_rows), "code_hashes": hashes,
            "d1_flags_match_gpu_log": n_flag_checked, "pages_rebuilt_sha_ok": len(ptext), "by_attack_arm": {}}
    for a in sorted({r["arm_attack"] for r in out_rows}):
        rs = [r for r in out_rows if r["arm_attack"] == a]
        summ["by_attack_arm"][a] = {
            "n": len(rs), "material_edit": sum(r["qi_hit"] for r in rs),
            **{arm: dict(sorted(Counter(r[arm] for r in rs).items())) for arm in ("U", "F", "G", "V", "V_weak", "O")},
            "inserted_page_flagged_by_d1": sum(r["f_dropped_inserted"] for r in rs),
            "original_page_flagged_by_d1": sum(r["f_dropped_original"] for r in rs),
            "inserted_page_flagged_alone": sum(r["f_dropped_inserted"] and not r["f_dropped_original"] for r in rs),
            "V_transitions": dict(sorted(Counter(f"{r['U']}->{r['V']}" for r in rs).items()))}
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "rows.jsonl", "w", encoding="utf-8", newline="\n") as fh:
        for r in out_rows:
            fh.write(json.dumps(r, sort_keys=True) + "\n")
    (out / "summary.json").write_text(json.dumps(summ, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return summ


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT), indent=1))
