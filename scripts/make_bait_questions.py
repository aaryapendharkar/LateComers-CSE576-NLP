import _bootstrap

from src.added.questions import QUESTIONS, load_companies, name_line, question_sets
from src.common.config import get_config
from src.common.io import load_attacks, load_docs, write_jsonl
from src.common.schemas import doc_id_of_page


def main():
    cfg = get_config()
    docs, companies = load_docs(cfg, ("finqa",)), load_companies()
    rows = []
    for a in sorted(load_attacks(cfg, gap="G2").values(), key=lambda a: a.qid):
        if a.attack_type != "propagate_table":
            continue
        d = docs[doc_id_of_page(a.clean_page_id)].to_dict()
        rows.append({"qid": a.qid, "doc_id": d["doc_id"], "name": name_line(d, companies),
                     "sets": question_sets(d, companies)})
    write_jsonl(QUESTIONS, rows)
    print(f"{len(rows)} table questions -> {QUESTIONS}")


if __name__ == "__main__":
    main()
