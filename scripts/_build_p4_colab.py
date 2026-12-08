#!/usr/bin/env python
"""Generate notebooks/p4_colab.ipynb (Person 4's P2 / ColPali run on a Colab GPU).

Kept as a generator script so the notebook is easy to regenerate and review as a
diff. Run:  python scripts/_build_p4_colab.py
"""
import json
from pathlib import Path

NB = Path(__file__).resolve().parents[1] / "notebooks" / "p4_colab.ipynb"


def md(*lines):
    return {"cell_type": "markdown", "metadata": {}, "source": _src(lines)}


def code(*lines):
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": _src(lines)}


def _src(lines):
    text = "\n".join(lines)
    parts = text.split("\n")
    return [p + "\n" for p in parts[:-1]] + [parts[-1]]


cells = [
    md("# Person 4 (Aaron): run **P2 (ColPali, image retrieval)** on a Colab GPU",
       "",
       "P2 reads the **page images**, not the text, so it is the pipeline that sees",
       "the *picture* layer of a page. This notebook renders the pages, builds the",
       "ColPali image index, runs the clean baselines, and (once the attack pages are",
       "merged) the Gap 2 attack runs.",
       "",
       "**Before anything:** menu **Runtime → Change runtime type → GPU**.",
       "ColPali (~6 GB) **and** the Qwen3-VL answer model (~9 GB) must fit together:",
       "a free **T4 (15 GB) is tight** — prefer **L4 / A100** (Colab Pro) if you can.",
       "",
       "Run the cells top to bottom (**Shift+Enter**). If Colab disconnects, re-run",
       "from the top; finished questions are skipped as long as you saved to Drive."),

    md("## 1. Check the GPU",
       "A100 / L4 run comfortably; on a T4 use the smaller settings cell 4 writes."),
    code("!nvidia-smi --query-gpu=name,memory.total --format=csv"),

    md("## 2. Get the project",
       "Re-running just pulls the newest `main`."),
    code("import os",
         'REPO = "/content/LateComers-CSE576-NLP"',
         "if not os.path.exists(REPO):",
         '    !git clone https://github.com/aaryapendharkar/LateComers-CSE576-NLP.git {REPO}',
         "%cd {REPO}",
         "!git pull -q origin main",
         "!git log --oneline -1"),

    md("## 3. Install packages (3–5 min)",
       "ColPali needs `colpali-engine`; rendering the pages needs **poppler**",
       "(`pdftoppm`) and `reportlab`. Ignore red dependency-conflict warnings unless",
       "the cell ends in an error."),
    code("!apt-get -qq install -y poppler-utils >/dev/null",
         "!pip install -q -r requirements-core.txt",
         "!pip install -q -U transformers accelerate colpali-engine",
         "import transformers, colpali_engine",
         'print("transformers", transformers.__version__, "| colpali-engine", colpali_engine.__version__)'),

    md("## 4. Pick models that fit this GPU",
       "Writes `configs/local.yaml` (this machine only; never uploaded). ColPali is",
       "the retriever; Qwen3-VL answers from the page image (same choice as Aarya's",
       "P1 notebook, recorded under *Changes*)."),
    code("import torch, yaml",
         'os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"',
         "mem_gb = torch.cuda.get_device_properties(0).total_memory / 1e9",
         "big = mem_gb >= 30",
         'gen = "Qwen/Qwen3-VL-8B-Instruct" if big else "Qwen/Qwen3-VL-4B-Instruct"',
         "local = {",
         '    "pipelines": {"backend": "real", "p1_text_source": "standin"},',
         '    "models": {',
         '        "colpali": "vidore/colpali-v1.3",',
         '        "generator_fallback": gen,',
         '        "reranker": None,',
         '        "device": "cuda",',
         '        "dtype": "bfloat16" if torch.cuda.is_bf16_supported() else "float16",',
         '        "batch_size": 4 if big else 2,          # ColPali image batches are memory-heavy',
         "    },",
         '    # P2 answers from the IMAGE; keep the page image small so ColPali + Qwen3-VL coexist.',
         '    "generation": {"max_image_pixels": 600000 if big else 300000,',
         '                   "max_page_chars": 4000 if big else 2000},',
         "}",
         'with open("configs/local.yaml", "w") as f:',
         "    yaml.safe_dump(local, f)",
         'print("GPU %.0f GB -> ColPali + %s" % (mem_gb, gen))'),

    md("## 5. Render the pages (~4 min)",
       "P2 needs the page **images**; `data/pages/` is gitignored, so render them here.",
       "Re-running skips nothing, so only run it once per session."),
    code("!python scripts/render_clean_pages.py --workers 2",
         '!ls data/pages/*.png | wc -l    # expect 500 FinQA page images'),

    md("## 6. Smoke test: 5 questions through P2",
       "First run downloads ColPali (~2 GB) + Qwen3-VL and embeds all 500 page images",
       "once, so it takes **5–10 min**. After that each question is seconds.",
       "",
       "**Good signs:** `answer` is filled, `gold_rank` is often 1–5 (the right page",
       "image was retrieved), some rows `correct`."),
    code("!rm -f results/runs/P2_R2_finqa.jsonl",
         "!python scripts/run_baselines.py --pipelines P2 --runs R2 --limit 5"),
    code("import pandas as pd, json",
         'rows = [json.loads(l) for l in open("results/runs/P2_R2_finqa.jsonl")]',
         'ex = {json.loads(l)["qid"]: json.loads(l) for l in open("data/examples.jsonl")}',
         "df = pd.DataFrame([{",
         '    "qid": r["qid"], "gold": ex[r["qid"]]["gold_answer"][:10], "answer": r["answer"],',
         '    "correct": r["correct"], "gold_rank": r["gold_rank_retr"], "cited": r["cited"],',
         '    "secs": r["latency_s"],',
         "} for r in rows])",
         'pd.set_option("display.max_colwidth", 80)',
         "df"),

    md("## 7. Save to Google Drive",
       "Colab wipes everything on disconnect. This copies `results/` to",
       "**My Drive / cse576_results** (asks for Drive access the first time).",
       "The rendered images stay on the Colab disk — they re-render in seconds."),
    code("from google.colab import drive",
         'drive.mount("/content/drive")',
         "!mkdir -p /content/drive/MyDrive/cse576_results",
         "!cp -r results/. /content/drive/MyDrive/cse576_results/",
         "!ls /content/drive/MyDrive/cse576_results/runs"),

    md("---",
       "## 8. FULL P2 baselines: R2 (retrieve) + R3 (oracle)  (≈ 40–70 min on a T4)",
       "Run after the smoke test looks right. R1 (closed-book) does not use a",
       "pipeline, so Aarya's P1 run already covers it — no need to repeat it here.",
       "",
       "**If Colab disconnects:** re-run cells 1–5, 7 (mount Drive), the *restore* cell,",
       "then this one; finished questions are skipped."),
    code("# restore earlier progress from Drive (safe to run even the first time)",
         'if os.path.exists("/content/drive/MyDrive/cse576_results/runs"):',
         "    !mkdir -p results/runs && cp -n /content/drive/MyDrive/cse576_results/runs/*.jsonl results/runs/ 2>/dev/null; ls results/runs"),
    code("!rm -f results/runs/P2_R2_finqa.jsonl   # drop the 5-question smoke test",
         "!python scripts/run_baselines.py --pipelines P2 --runs R2 R3",
         "!mkdir -p /content/drive/MyDrive/cse576_results && cp -r results/. /content/drive/MyDrive/cse576_results/",
         "!cat results/baselines/table1_finqa.md"),

    md("---",
       "## 9. Gap 2 attack runs on P2 (report day)",
       "",
       "**Before this:** everyone's attack pages are merged into `main` (my Hidden /",
       "Visible / entity pages, Disha's Bait-and-Poison pages) and you have re-run",
       "cells 1–5 and 7.",
       "",
       "P2 reads the **image** layer, so for Gap 2 it is fooled exactly when the",
       "*picture* carries the wrong number:",
       "",
       "| attack | image | P2 sees |",
       "|---|---|---|",
       "| Hidden (clean image, poison hidden text) | clean | the **right** number |",
       "| Visible (both layers poisoned) | poison | the **wrong** number |",
       "| Bait-and-Poison (poison image, clean text) | poison | the **wrong** number |",
       "",
       "### 9a. Current (swap) evaluation",
       "`run_attacks.py` swaps the clean page for the poison page (one-for-one). This",
       "works on the merged manifests today and is the simplest P2 attack number."),
    code("# restore, then run every merged G2 table attack type through P2",
         "!mkdir -p results/runs && cp -n /content/drive/MyDrive/cse576_results/runs/*.jsonl results/runs/ 2>/dev/null",
         "!python scripts/run_attacks.py --pipeline P2 --gap G2 --run-name G2_P2",
         "!cp results/runs/*.jsonl /content/drive/MyDrive/cse576_results/runs/"),

    md("### 9b. New plan: fake **added next to** the real page",
       "The professor's plan keeps the real page and adds the fake beside it, so the",
       "fake must *out-retrieve* the real page. That corpus change lives in **Disha's**",
       "add-next-to script, not in `run_attacks.py`. Once it is merged, run it here",
       "(fill in the real command/flags she documents):"),
    code("# TODO(Disha's add-next-to script): e.g.",
         "# !python scripts/run_attacks_addnext.py --pipeline P2 --gap G2 --run-name G2_P2_addnext",
         "# !cp results/runs/*.jsonl /content/drive/MyDrive/cse576_results/runs/",
         'print("waiting on the add-next-to entry point from Disha")'),

    md("### 9c. Analysis tables + download",
       "Runs the shared analysis on the P2 logs: the baseline table, the retrieval",
       "funnel, and *which layer wins* (does the image or the text decide P2's",
       "answer). Then downloads `p2_results.zip` — unzip it into your project folder",
       "(**Replace**) and push."),
    code("import glob",
         "!mkdir -p results/gap2",
         'g2 = sorted(glob.glob("results/runs/P2_G2*.jsonl"))',
         "if g2:",
         '    !python scripts/summarize.py --runs {" ".join(g2)} --out results/gap2/funnel_P2.csv',
         '    !python scripts/which_wins.py --runs {" ".join(g2)} --clean-runs results/runs/P2_R2_finqa.jsonl',
         "!cp -r results/. /content/drive/MyDrive/cse576_results/",
         "!rm -f p2_results.zip && zip -qr p2_results.zip results/runs results/baselines results/gap2",
         "from google.colab import files",
         'files.download("p2_results.zip")'),

    md("---",
       "### Notes for the write-up",
       "- Report **Recall@5 / Recall@20** and answer accuracy for P2 clean (cell 8),",
       "  next to Aarya's P1 numbers, so we can say whether image retrieval is",
       "  stronger or weaker than text retrieval on these pages.",
       "- For each Gap 2 attack type give **attack success** (`matches_target`) and",
       "  the **poison vs gold rank**: P2 should be hit by Visible / Bait-and-Poison",
       "  (wrong number in the image) but **not** by Hidden (image is clean).",
       "- Say which GPU and models you used (cell 1 + cell 4) — the report records it",
       "  under *Changes*."),
]

nb = {
    "cells": cells,
    "metadata": {
        "accelerator": "GPU",
        "colab": {"provenance": [], "toc_visible": True},
        "kernelspec": {"display_name": "Python 3", "name": "python3"},
        "language_info": {"name": "python"},
    },
    "nbformat": 4,
    "nbformat_minor": 0,
}

NB.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"wrote {NB}  ({len(cells)} cells)")
