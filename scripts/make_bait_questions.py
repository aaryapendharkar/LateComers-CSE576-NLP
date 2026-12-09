import _bootstrap
import argparse

from src.added.pages import KINDS
from src.added.questions import (QUESTIONS, chart_name_line, chart_question_sets, load_companies, name_line,
                                 question_sets)
from src.common.config import get_config
from src.common.io import load_attacks, load_docs, write_jsonl
from src.common.schemas import doc_id_of_page


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=list(KINDS), default="table")
    kind = ap.parse_args().kind
    cfg = get_config()
    docs, companies = load_docs(cfg, (KINDS[kind].source,)), load_companies()
    rows = []
    for a in sorted(load_attacks(cfg, gap="G2").values(), key=lambda a: a.qid):
        if a.attack_type != f"propagate_{kind}":
            continue
        d = docs[doc_id_of_page(a.clean_page_id)].to_dict()
        name, sets = ((chart_name_line(d), chart_question_sets(d)) if kind == "chart"
                      else (name_line(d, companies), question_sets(d, companies)))
        rows.append({"qid": a.qid, "doc_id": d["doc_id"], "name": name, "sets": sets})
    out = f"{KINDS[kind].data}/{QUESTIONS}"
    write_jsonl(out, rows)
    print(f"{len(rows)} {kind} questions -> {out}")


if __name__ == "__main__":
    main()
