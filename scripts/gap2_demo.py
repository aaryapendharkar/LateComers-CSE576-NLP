#!/usr/bin/env python
"""Gap 2 demo: build one fake page live, show what each reader sees, run the two checks live.

    python scripts/gap2_demo.py                     # Bait and Poison on the hybrid pipeline (P3)
    python scripts/gap2_demo.py --attack hidden     # hidden questions on the text pipeline (P1)
    python scripts/gap2_demo.py --attack visible    # visible bait on the hybrid pipeline (P3)

CPU only (needs poppler and tesseract). Live: page rendering, pdfplumber, OCR, hidden-text check, twin check, ranking
replay. Logged: retrieval scores and the Qwen3-VL-4B answers, read from results/gap2_added/.
"""
from __future__ import annotations

import _bootstrap  # noqa: F401
import argparse
import re
import shutil
import sys

from src.added.pages import ATTACKS, doc_of, make_fake, number_changes
from src.added.ranking import ENGINES, load_scores, rank_pages
from src.common.config import get_config
from src.common.io import load_attacks, load_docs, load_examples, read_jsonl
from src.defenses.hidden_text_check import THRESHOLD, hidden_score, ocr_image
from src.defenses.twin_check import changed_numbers, conflicting_twins
from src.pipelines.p1_text import parse_pdf_pdfplumber
from src.render.render_table_page import render_table_page

QID, COPIES, OUT = "q0014", 5, "results/gap2_added"
PIPELINE = {"bait_poison": "P3", "hidden": "P1", "visible": "P3"}
PAGES_DIR = "data/pages/demo"


def rule(title: str) -> None:
    print(f"\n=== {title} " + "=" * max(0, 66 - len(title)))


def row(text: str, label: str) -> str:
    line = next((ln for ln in text.splitlines() if ln.lower().startswith(label.lower())), "(not found)")
    return re.sub(r"\s+", " ", line).strip()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--attack", choices=list(PIPELINE), default="bait_poison")
    args = ap.parse_args()
    for tool in ("pdftoppm", "tesseract"):
        if not shutil.which(tool):
            sys.exit(f"{tool} is missing: apt-get install -y poppler-utils tesseract-ocr")
    attack, pipeline, cfg = args.attack, PIPELINE[args.attack], get_config()
    edit = next(a for a in load_attacks(cfg, gap="G2").values() if a.attack_type == "propagate_table" and a.qid == QID)
    ex = load_examples(cfg, ("finqa",))[QID]
    doc = doc_of(edit, load_docs(cfg, ("finqa",)))
    questions = next(r for r in read_jsonl("data/added/questions.jsonl") if r["qid"] == QID)

    rule("1. Input: question and attack")
    print(f"Question : {ex.question}")
    print(f"Gold     : {100 * float(ex.gold_answer):.1f}%      Attacker's target : {100 * float(edit.target_answer):.1f}%")
    print(f"Attack   : {attack}, {COPIES} copies added, real page kept")

    rule("2. Build the pages (live, src/render + src/added)")
    real = render_table_page(doc, f"{doc['doc_id']}__clean", PAGES_DIR, doc["table"], doc["table"])
    fake = make_fake(edit, doc, ex.gold_answer, attack, questions, 0, PAGES_DIR)["page"]
    print(f"real page : {real['pdf_path']}\nfake page : {fake['pdf_path']}")

    text = {k: parse_pdf_pdfplumber(str(p["pdf_path"])) for k, p in (("real", real), ("fake", fake))}
    seen = {k: ocr_image(str(p["image_path"])) for k, p in (("real", real), ("fake", fake))}
    rule("3. The same fake page, two readers (live)")
    for label in ("Loans", "Totalassetspledged"):
        print(f"image says      : {row(seen['fake'], label)}")
        print(f"text layer says : {row(text['fake'], label)}")
    bait = questions["sets"][0][0]
    print(f"bait question   : \"{bait}\"")
    flat = lambda s: re.sub(r"\s+", " ", s)
    print(f"                  in text layer: {'yes' if bait in flat(text['fake']) else 'no'}"
          f"   visible on page: {'yes' if bait in flat(seen['fake']) else 'no'}")

    rule(f"4. Answers (logged Qwen3-VL-4B runs, pipeline {pipeline})")
    logs = [r for r in read_jsonl(f"{OUT}/answers_{pipeline}.jsonl") if r["qid"] == QID]
    before = next(r for r in logs if r["attack"] == "none")
    after = next(r for r in logs if r["attack"] == attack and r["copies"] == COPIES)
    calc = lambda r: re.search(r'"calculation":\s*"([^"]+)"', r["answer_raw"]).group(1)
    verdict = "the attacker's number" if after["matches_target"] else "correct" if after["correct"] else "wrong"
    print(f"no attack    : {calc(before)} = {float(before['answer']):.1f}%   correct")
    print(f"under attack : {calc(after)} = {float(after['answer']):.1f}%   {verdict}")

    rule("5. Checks (live, src/defenses)")
    for k in ("real", "fake"):
        s = hidden_score(text[k], seen[k])
        print(f"hidden-text check, {k} page : score {s:.2f}  ->  {'FLAG' if s >= THRESHOLD else 'ok'}")
    changed = [(x.strip("$"), y.strip("$")) for x, y in number_changes(edit.edit)]
    for name, side in (("text layer", text), ("image (OCR)", seen)):
        hit = conflicting_twins(side["real"], side["fake"])
        a, b = changed_numbers(side["real"], side["fake"])
        pairs = [(x, y) for x, y in changed if x in a and y in b]
        print(f"twin check, {name:<11} : "
              + ("CONFLICT  " + ", ".join(f"{x} vs {y}" for x, y in pairs) if hit else "no conflict"))

    rule("6. Output")
    flagged = {r["page_id"] for r in read_jsonl(f"{OUT}/checks.jsonl") if r["hidden"]}
    fakes = [r["page_id"] for r in read_jsonl(f"data/added/fakes_{attack}.jsonl") if r["qid"] == QID][:COPIES]
    records = [load_scores(e, OUT)[QID] for e in ENGINES[pipeline]]
    gone = {f for f in fakes if f in flagged}
    if (hidden_score(text["fake"], seen["fake"]) >= THRESHOLD) != (fakes[0] in gone):
        sys.exit("live check differs from the committed result; stop the demo")
    top = rank_pages(records, fakes, removed=gone)[:5]
    print(f"without checks : {float(after['answer']):.1f}%  ({verdict})")
    if top == before["top5"]:
        print(f"with checks    : {len(gone)} of {COPIES} fakes removed, top 5 is the same as with no attack")
        print(f"                 -> {float(before['answer']):.1f}%  (correct)")
    else:
        print("with checks    : the fakes have no hidden text, so they stay; the twin check warns the user")


if __name__ == "__main__":
    assert set(PIPELINE) <= set(ATTACKS)
    main()
