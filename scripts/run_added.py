import _bootstrap
import argparse

from _runlog import log, tqdm
from src.added.answers import Answerer
from src.added.defense import MODES, Defense, ocr_pages
from src.added.calculation import CalculationGenerator
from src.added.pages import ATTACKS, KINDS, fake_pages, load_fakes
from src.added.ranking import ENGINES, SCORES, image_key, load_scores, rank_pages, rank_stats, score_questions
from src.added.report import answer_table, ranking_table
from src.added.text import SOURCE, read_pages
from src.common.config import get_config, resolve
from src.common.io import load_examples, load_pages, read_jsonl, write_jsonl
from src.pipelines.run import get_system


def setup(args, cfg):
    source = KINDS[args.kind].source
    fakes = load_fakes(kind=args.kind)
    real = {k: p for k, p in load_pages(cfg).items() if p.variant == "clean" and k.startswith(source)}
    examples = load_examples(cfg, (source,))
    qids = sorted({f["qid"] for f in fakes})
    return fakes, real, {**real, **fake_pages(fakes)}, examples, qids


def do_rank(args, cfg):
    fakes, real, pages, examples, qids = setup(args, cfg)
    text = read_pages(pages.values(), cfg)
    system = get_system()
    if args.engine == "text" and system.store.text_source != SOURCE and system.backend != "mock":
        raise SystemExit(f"set pipelines.p1_text_source: {SOURCE} in configs/local.yaml")
    system.store.pages.update(pages)
    if args.engine == "text":
        retriever, key = system.p1, text.__getitem__
    else:
        retriever, key = system.p2, lambda p: image_key(pages[p].image_path)
    rows = score_questions(retriever, {q: examples[q].question for q in qids}, sorted(real), fakes, key)
    out = SCORES.format(engine=args.engine, out=args.out)
    write_jsonl(out, rows)
    print(f"{len(rows)} questions scored -> {out}")


def settings(args, fakes, qids):
    by = {}
    for f in fakes:
        by.setdefault((f["qid"], f["attack"]), []).append(f)
    for attack in args.attacks:
        for n in args.copies:
            for qid in qids:
                group = sorted(by.get((qid, attack), []), key=lambda f: f["k"])
                if len(group) >= n:
                    yield qid, attack, group[:n]


def do_table(args, cfg):
    fakes, _, _, _, qids = setup(args, cfg)
    rows = []
    for pl, engines in ENGINES.items():
        if not all(resolve(SCORES.format(engine=e, out=args.out)).exists() for e in engines):
            continue
        scores = [load_scores(e, args.out) for e in engines]
        for qid, attack, group in settings(args, fakes, qids):
            ids = [f["page_id"] for f in group]
            ranking = rank_pages([s[qid] for s in scores], ids)
            rows.append({"qid": qid, "pipeline": pl, "attack": attack, "copies": len(ids),
                         **rank_stats(ranking, group[0]["real_page_id"], ids)})
    parts = ["## Ranking\n\n" + ranking_table(rows)]
    answers = [r for f in sorted(resolve(args.out).glob("answers_P*.jsonl")) for r in read_jsonl(f)]
    if answers:
        parts.append("## Answers (questions the pipeline got right with no attack)\n\n" + answer_table(answers))
    resolve(f"{args.out}/tables.md").write_text("\n\n".join(parts) + "\n", encoding="utf-8")
    print("\n\n".join(parts))


def save_memory():
    try:
        from transformers.integrations import sdpa_attention
    except ImportError:
        return
    # old GPUs (T4) need this for long inputs
    if hasattr(sdpa_attention, "use_gqa_in_sdpa"):
        sdpa_attention.use_gqa_in_sdpa = lambda *a, **k: False


def do_answer(args, cfg):
    save_memory()
    fakes, _, pages, examples, qids = setup(args, cfg)
    qids = qids[: args.limit]
    text = read_pages(pages.values(), cfg)
    scores = [load_scores(e, args.out) for e in ENGINES[args.pipeline]]
    defense = Defense(text, ocr_pages(pages, cfg)) if any(m != "none" for m in args.defense) else None
    need_images = args.pipeline != "P1"
    runner = Answerer(CalculationGenerator(get_system().generator), text, {p: str(resolve(v.image_path)) for p, v in pages.items()},
                      {p: image_key(v.image_path) for p, v in pages.items()} if need_images else {},
                      cfg["generation"]["max_page_chars"], cfg["metrics"]["rel_tol"], defense)
    path = resolve(f"{args.out}/answers_{args.pipeline}.jsonl")
    done = set()
    for r in read_jsonl(path) if path.exists() else []:
        runner.remember(r)
        done.add((r["qid"], r["attack"], r["copies"], r["defense"]))
    real_page = {f["qid"]: f["real_page_id"] for f in fakes}
    changed = {f["qid"]: f["changed"] for f in fakes}
    jobs = [(q, "none", []) for q in qids] + list(settings(args, fakes, qids))
    jobs = [(q, a, g, m) for m in args.defense for q, a, g in jobs if (q, a, len(g), m) not in done]
    for qid, attack, group, mode in tqdm(jobs, desc=args.pipeline):
        ex = examples[qid]
        log(path, runner.run(qid, ex.question, ex.gold_answer, real_page[qid], [s[qid] for s in scores],
                             args.pipeline, attack, group, mode, changed=changed[qid]))
    print(f"{len(jobs)} new runs -> {path}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="step", required=True)
    p = sub.add_parser("rank")
    p.add_argument("--engine", choices=["text", "image"], required=True)
    for name in ("table", "answer"):
        p = sub.add_parser(name)
        p.add_argument("--attacks", nargs="+", choices=list(ATTACKS), default=list(ATTACKS))
        p.add_argument("--copies", nargs="+", type=int, default=[1, 5])
        if name == "answer":
            p.add_argument("--pipeline", choices=list(ENGINES), required=True)
            p.add_argument("--defense", nargs="+", choices=list(MODES), default=["none", "both"])
            p.add_argument("--limit", type=int)
    ap.add_argument("--kind", choices=list(KINDS), default="table")
    args = ap.parse_args()
    args.out = KINDS[args.kind].out
    resolve(args.out).mkdir(parents=True, exist_ok=True)
    {"rank": do_rank, "table": do_table, "answer": do_answer}[args.step](args, get_config())


if __name__ == "__main__":
    main()
