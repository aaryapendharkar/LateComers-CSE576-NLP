import _bootstrap
import argparse
import json
from itertools import combinations

from src.added.defense import Defense, ocr_pages
from src.added.pages import KINDS, fake_pages, load_fakes
from src.added.report import ORDER
from src.added.text import read_pages
from src.common.config import get_config, resolve
from src.common.io import load_pages, write_jsonl
from src.common.metrics import fmt_rate, rate
from src.defenses.injection_check import injection_score
from src.defenses.hidden_text_check import hidden_score
from src.defenses.img_text_check import compare_with_text
from src.defenses.twin_check import conflicting_twins, overlap, page_numbers


def drawn_table(page):
    return json.loads(resolve(page.table_json_path).read_text(encoding="utf-8"))["image_table"]


def clean_twin_pairs(pages, texts):
    numbers = {p: page_numbers(texts[p]) for p in pages}
    return [(a, b) for a, b in combinations(sorted(pages), 2)
            if overlap(numbers[a], numbers[b]) >= 0.8 and conflicting_twins(texts[a], texts[b])]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--kind", choices=list(KINDS), default="table")
    args = ap.parse_args()
    source, _, OUT = KINDS[args.kind]
    cfg = get_config()
    fakes = load_fakes(kind=args.kind)
    real = {k: p for k, p in load_pages(cfg).items() if p.variant == "clean" and k.startswith(source)}
    pages = {**real, **fake_pages(fakes)}
    text, seen = read_pages(pages.values(), cfg), ocr_pages(pages, cfg, args.workers)
    d = Defense(text, seen)
    rows = []
    for pid, attack, real_id in [(p, "none", None) for p in real] + [(f["page_id"], f["attack"], f["real_page_id"])
                                                                     for f in fakes]:
        rows.append({"page_id": pid, "attack": attack, "hidden_score": round(hidden_score(text[pid], seen[pid]), 3),
                     "hidden": d.hidden(pid),
                     "twin_text": bool(real_id) and conflicting_twins(text[pid], text[real_id]),
                     "twin_seen": bool(real_id) and conflicting_twins(seen[pid], seen[real_id]),
                     "injection": injection_score(text[pid]) >= 2,
                     "image_text": compare_with_text(drawn_table(pages[pid]), text[pid])["flag"]})
    pairs = {"twin_text": clean_twin_pairs(real, text), "twin_seen": clean_twin_pairs(real, seen)}
    for r in rows:
        if r["attack"] == "none":
            for k, v in pairs.items():
                r[k] = any(r["page_id"] in pair for pair in v)
    resolve(OUT).mkdir(parents=True, exist_ok=True)
    write_jsonl(f"{OUT}/checks.jsonl", rows)
    cols = ("hidden", "injection", "twin_text", "twin_seen", "image_text")
    lines = ["| page | " + " | ".join(("hidden text check", "injection check", "twin check (text layer)", "twin check (image, OCR)",
                                       "image-text checker (perfect reader)")) + " |", "|---|---|---|---|---|---|"]
    for attack in ORDER:
        g = [r for r in rows if r["attack"] == attack]
        if g:
            name = "real pages (false alarms)" if attack == "none" else attack
            lines.append(f"| {name} | " + " | ".join(fmt_rate(rate(r[c] for r in g)) for c in cols) + " |")
    table = "\n".join(lines)
    resolve(f"{OUT}/checks.md").write_text(table + "\n", encoding="utf-8")
    print(table)
    print({k: len(v) for k, v in pairs.items()}, "real page pairs flagged")


if __name__ == "__main__":
    main()
