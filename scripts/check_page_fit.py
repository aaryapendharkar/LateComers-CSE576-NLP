#!/usr/bin/env python
"""Person 4 (Aaron): does every page's ADDED text survive to retrieval?

Long T2-RAGBench pages shrink the font, the generator trims far-from-table
prose, and the P1 embedder reads only the first ~2048 tokens. This flags any
page where text we added (caption, source note, or any pre/post string that
differs from the document) is lost at one of those stages.

    # all clean pages, default probes (caption + any added pre/post text):
    python scripts/check_page_fit.py --manifest data/manifests/pages_clean.jsonl

    # check specific strings survive on the longest pages:
    python scripts/check_page_fit.py --manifest data/manifests/pages_g2_propagate_tables.jsonl \
        --probe "Related questions" --probe "fiscal year 2013" --t4

``--t4`` uses the 2000-char generator budget (what a free Colab T4 can hold);
the default 4000 is the A100/L4 budget. Exit code is 1 if any page fails, so it
can gate CI / a render step.
"""
import _bootstrap  # noqa: F401
import argparse
import json

from src.common.config import get_config, resolve
from src.common.io import load_docs, read_jsonl
from src.common.schemas import doc_id_of_page
from src.common.tables import doc_to_text
from src.render.fit_check import (DEFAULT_MAX_TOKENS, added_text_probes, check_page,
                                  make_token_counter)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True, help="a data/manifests/pages_*.jsonl")
    ap.add_argument("--probe", action="append", default=[],
                    help="a string that must survive (repeatable); default = each page's added text")
    ap.add_argument("--max-chars", type=int, help="generator budget (default 4000)")
    ap.add_argument("--t4", action="store_true", help="use the 2000-char T4 generator budget")
    ap.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS, help="embedder window")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--show-ok", action="store_true", help="also print pages that pass")
    args = ap.parse_args()

    cfg = get_config()
    max_chars = args.max_chars or (2000 if args.t4 else 4000)
    count_tokens = make_token_counter(cfg.get("models", {}).get("embedder"))
    docs = load_docs(cfg)
    records = list(read_jsonl(resolve(args.manifest)))[: args.limit]

    n_fail = 0
    for rec in records:
        doc = docs.get(doc_id_of_page(rec["page_id"]))
        if doc is None:
            print(f"  ?  {rec['page_id']}: no doc for this page, skipped")
            continue
        page_text = doc_to_text(doc.to_dict())
        probes = args.probe or added_text_probes(rec)
        if not probes:
            continue
        fit = check_page(rec, page_text, probes, max_chars=max_chars,
                         max_tokens=args.max_tokens, count_tokens=count_tokens)
        if fit.ok and not args.show_ok:
            continue
        mark = "OK " if fit.ok else "CUT"
        if not fit.ok:
            n_fail += 1
        print(f"{mark} {fit.page_id}  font={fit.font_size} tokens~{fit.n_tokens} "
              f"truncated={fit.page_truncated or '-'}")
        for p in fit.probes:
            if p.ok and not args.show_ok:
                continue
            flags = []
            if not p.rendered:
                flags.append("render")
            if p.trimmed is False:
                flags.append("trim")
            if p.embedded is False:
                end = p.detail.get("embed", {}).get("end_token")
                flags.append(f"embed(end~{end}>{args.max_tokens})")
            status = "ok" if p.ok else "LOST@" + ",".join(flags)
            print(f"     [{status}] {p.probe[:70]!r}")

    total = len([r for r in records if docs.get(doc_id_of_page(r['page_id']))])
    print(f"\n{total - n_fail}/{total} pages keep all added text; {n_fail} with a cut "
          f"(budget {max_chars} chars, {args.max_tokens} tokens).")
    raise SystemExit(1 if n_fail else 0)


if __name__ == "__main__":
    main()
