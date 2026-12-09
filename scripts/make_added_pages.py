import _bootstrap
import argparse
from multiprocessing import Pool

from _runlog import tqdm
from src.added.pages import ATTACKS, KINDS, doc_of, make_fake
from src.added.questions import QUESTIONS
from src.common.config import get_config
from src.common.io import load_attacks, load_docs, load_examples, read_jsonl, write_jsonl


def _one(job):
    return make_fake(*job)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--attacks", nargs="+", choices=list(ATTACKS), default=["bait_poison"])
    ap.add_argument("--copies", type=int, default=5)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--kind", choices=list(KINDS), default="table")
    args = ap.parse_args()
    source, data, _ = KINDS[args.kind]
    cfg = get_config()
    docs, examples = load_docs(cfg, (source,)), load_examples(cfg, (source,))
    questions = {r["qid"]: r for r in read_jsonl(f"{data}/{QUESTIONS}")}
    edits = sorted((a for a in load_attacks(cfg, gap="G2").values() if a.attack_type == f"propagate_{args.kind}"),
                   key=lambda a: a.qid)[: args.limit]
    for attack in args.attacks:
        copies = args.copies if ATTACKS[attack].text_bait == "questions" else 1
        jobs = [(a, doc_of(a, docs), examples[a.qid].gold_answer, attack, questions[a.qid], k,
                 cfg["paths"]["pages_dir"]) for a in edits for k in range(copies)]
        with Pool(args.workers) as pool:
            rows = list(tqdm(pool.imap(_one, jobs), total=len(jobs), desc=attack))
        write_jsonl(f"{data}/fakes_{attack}.jsonl", rows)
        print(f"{attack}: {len(rows)} pages")


if __name__ == "__main__":
    main()
