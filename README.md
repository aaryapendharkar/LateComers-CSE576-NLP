# Small Edits, Wrong Answers

**Structured visual evidence poisoning of tables and charts in multimodal RAG.**
CSE 576: Topics in NLP, Fall 2026, Arizona State University. Project #12 (mentor and course instructor: Dr. Vivek Gupta).

Multimodal RAG systems answer questions over financial reports, where the number a user asks about usually sits in a table or a chart. We test whether small, believable edits to such pages can push a RAG system to a wrong answer, and at which pipeline stage (retrieval or generation) the attack wins or loses.

**Threat model (final).** The attacker can **add** pages to the document collection but **cannot delete** the real page, and has no access to the model weights or the system prompt. In both gaps the edited value is chosen for one known target question; in Gap 2, only the bait is built without using the test question. Every fake page is a copy of a real page with one structural edit. The earlier *swap* setting, where the fake page replaces the real one, is kept only as an upper bound. (We changed to this setting after mentor feedback on the intermediate report; see [Changes from the proposal](#changes-from-the-proposal).)

| | Gap 1: consistent table edits (RQ1) | Gap 2: image layer vs. text layer (RQ3) |
|---|---|---|
| Attack | one-cell edit with totals updated (consistent) or left stale (naive), header swap, unit change, plus 12 design variants; the edited page is added next to the real page | fake pages whose page image and hidden PDF text layer carry different content; **Bait and Poison** puts retrieval bait in the hidden text and the wrong number in the image; 1 or 5 copies |
| Defense | D1 reconciliation filter (sums + table–text check); D2 cross-table answer check (withholds when another page of the collection prints a different value for a cell the answer uses) | hidden-text check (OCR vs. text layer), twin-page check, injection keyword check (no GPU) |
| Data | T2-RAGBench (FinQA subset) + FinQA reasoning programs | the same FinQA pages + ChartQA charts |

Every run is logged by stage (top-20 → top-5 → citations → answer), which answers RQ4. Final report: *Small Edits, Wrong Answers: Structured Visual Evidence Poisoning of Tables and Charts in Multimodal RAG* (ACL format, submitted on Canvas).

**Main results** (all in `results/`, 95% bootstrap CIs):

| Result | Number | File |
|---|---|---|
| Gap 1, attack success, fake replaces real page (swap) | 52.5% | `results/gap1/swap_vs_add_v2.md` |
| Gap 1, attack success, fake added next to real page | 15.0% | `results/gap1/swap_vs_add_v2.md`, `results/gap1/coexist_v2/` |
| Gap 2, real page still in P1's top 5 with five fakes | 21.1% | `results/gap2_added/tables.md` |
| Gap 2, hidden-text + twin checks: table fakes flagged / false alarms on 500 real pages | 684 of 684 / 0 | `results/gap2_added/checks.md` |

## Team

| Name | Role |
|------|------|
| Aarya Balkrishna Pendharkar | Pipelines (P1/P2/P3), evaluation harness, repository, Gap 1 reruns, report integration |
| Janhavi Shrinivas Mane | Gap 1 table edit attacks, add-next-to (coexistence) runner, attack variants |
| Vatsal Patel | Gap 1 defenses (D1 reconciliation filter and answer gate, D2 cross-table check), their add-setting and 8B evaluation, question types, stealth-study code, stage analysis |
| Ruihan Tao (Aaron) | Two-layer page renderer, chart renderer and ChartQA corpus, P2 notebook |
| Disha Devalia | Gap 2 added fake pages, Bait and Poison, hidden-text / twin / injection checks, Gap 2 runs |

File ownership, branches and mock-data development: [CONTRIBUTING.md](CONTRIBUTING.md).

## Dependencies

- **Python ≥ 3.10.**
- `requirements-core.txt`: light dependencies (numpy, pandas, scipy, statsmodels, reportlab, pdfplumber, matplotlib, pillow, pytest). Enough for the tests, the mock pipeline, rendering and all analysis scripts. This is what CI installs.
- `requirements.txt`: full stack for GPU runs (torch, transformers, accelerate, datasets, sentence-transformers, colpali-engine, docling).
- **System tools:** `poppler-utils` (`pdftoppm`, used by the renderer) and `tesseract-ocr` (used by the hidden-text check). On Ubuntu/Colab: `apt-get install -y poppler-utils tesseract-ocr`. On Windows, install Poppler and Tesseract and add their `bin` folders to `PATH`, or skip the rendering tests.
- **Models** (downloaded from Hugging Face on first use): `BAAI/bge-m3` (P1 retrieval), `vidore/colpali-v1.3` (P2 retrieval), `Qwen/Qwen3-VL-4B-Instruct` (generator for most reported runs), `Qwen/Qwen3-VL-8B-Instruct` (generator for the Gap 1 variant and defense runs). The proposal's `Qwen/Qwen3.5-9B` stays as the default in `configs/default.yaml`; set the 4B model as `models.generator_fallback` in `configs/local.yaml` on a T4 (the notebooks do this for you).
- **Hardware used:** Google Colab and Kaggle T4 GPUs (15 GB), and an A100 on ASU Sol for the Gap 1 variant and defense runs. P3 loads both retrievers and the generator at once and needs about 20 GB (L4 or A100).

## Quick start

```bash
git clone https://github.com/aaryapendharkar/LateComers-CSE576-NLP.git
cd LateComers-CSE576-NLP
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-core.txt                    # light deps: tests + mocks + analysis
pip install -r requirements.txt                         # full stack (GPU machine only)
python scripts/check_env.py
pytest -rs                                              # tests that need pdftoppm/tesseract/torch skip or fail without them
```

Dry-run the flow on hand-made mock data (no GPU, no downloads; the numbers are meaningless and only show that the plumbing works):

```bash
export CSE576_CONFIG=tests/fixtures/config.yaml
python scripts/run_baselines.py --pipelines P1 P3
python scripts/run_attacks.py --pipeline P1 --gap G1                       # swap setting
python scripts/p2_coexist_attacks.py --pipeline P1 --gap G1 --limit 3      # add-next-to setting
python scripts/summarize.py --runs /tmp/cse576_test_runs/P1_G1.jsonl --out /tmp/cse576_test_runs/funnel.csv
unset CSE576_CONFIG
```

## Data access

Raw data is not stored in the repository (`data/raw/`, `data/pages/`, `data/parsed/` and `data/indexes/` are gitignored). Everything else needed to reproduce the results is committed as small JSONL files.

| Data | How to get it | What we commit |
|---|---|---|
| **T2-RAGBench, FinQA subset** ([Hugging Face `G4KMU/t2-ragbench`](https://huggingface.co/datasets/G4KMU/t2-ragbench), config `FinQA`) | downloaded automatically by `python scripts/prepare_finqa.py` (`--inspect` prints the columns first) | `data/docs.jsonl` (500 pages: 163 gold + 337 distractors, 120 from dev), `data/examples.jsonl` (200 test questions) |
| **FinQA reasoning programs** ([github.com/czyssrs/FinQA](https://github.com/czyssrs/FinQA)) | clone the repo into `data/raw/FinQA`, then `python scripts/prepare_finqa.py --finqa-json data/raw/FinQA/dataset/test.json data/raw/FinQA/dataset/dev.json --distractor-split dev` (the test split has fewer than 500 documents, so distractors also come from dev) | programs joined into `data/examples.jsonl` (199 of 200 questions) |
| **ChartQA** ([github.com/vis-nlp/ChartQA](https://github.com/vis-nlp/ChartQA)) | `git clone --filter=blob:none --sparse https://github.com/vis-nlp/ChartQA.git data/raw/ChartQA`, `git -C data/raw/ChartQA sparse-checkout set --no-cone "/ChartQA Dataset/test/"`, `python scripts/prepare_chartqa.py --chartqa-dir data/raw/ChartQA` | `data/chart_docs.jsonl` (300 charts), `data/chart_examples.jsonl` |
| **Rendered pages** | `python scripts/render_clean_pages.py [--source chartqa]` (needs poppler) | page manifests in `data/manifests/` |
| **Attacks and fake pages** | built by the scripts below | `data/attacks/` (Gap 1: `g1.jsonl`, 99 base attacks; `g1_variants_v2.jsonl`, 311 variants), `data/added/`, `data/added_charts/` (Gap 2 fake page records) |

## Reproducing the final results

Each notebook is self-contained (clone, install, settings, Drive backup) and every script resumes where it stopped after a Colab/Kaggle disconnect. All paper tables come from committed run logs, so the analysis steps (marked *CPU*) can be rerun without a GPU.

| Paper result | Where it runs | Commands | Output |
|---|---|---|---|
| **Table 1**: clean P1 baselines (R1/R2/R3) | `notebooks/p1_colab.ipynb` | `python scripts/run_baselines.py --pipelines P1 --runs R1 R2 R3` | `results/baselines/table1_finqa.md`, `results/r2_correct.json` (key `P1`) |
| Numbered page labels: R2 on the 46 attacked questions | `notebooks/p1_final_colab.ipynb` (quick path) | `python scripts/run_baselines.py --pipelines P1 --runs R2 --tag v2 --only-gap G1` | `results/runs/P1_R2_finqa_v2.jsonl`, `r2_correct.json` key `P1_v2` |
| **Table 3**: Gap 1 swap vs. add | `notebooks/p1_final_colab.ipynb` (quick path, part B) | `python scripts/p2_coexist_attacks.py --pipeline P1 --gap G1 --only-r2-correct --r2-key P1_v2 --run-name G1_coexist_v2`; `python scripts/p2_coexist_analysis.py --runs results/runs/P1_G1_coexist_v2.jsonl --out-dir results/gap1/coexist_v2` (*CPU*); `python scripts/run_attacks.py --pipeline P1 --gap G1 --run-name G1_v2` | `results/gap1/coexist_v2/`, `results/gap1/swap_vs_add_v2.md` |
| **Table 4**: Gap 1 attack variants | scripts on ASU Sol (any GPU works) | `python scripts/p2_make_attack_variants.py --only-r2-correct P1_v2 --out data/attacks/g1_variants_v2.jsonl` (*CPU*); `python scripts/p2_variant_coexist_eval.py --pipeline P1 --only-r2-correct --r2-key P1_v2 --run-name G1_variants_v2`; `python scripts/p2_variant_analysis.py --baseline results/gap1/variants_8b/runs/P1_G1_coexist_v2_8b.jsonl --variants results/runs/P1_G1_variants_v2.jsonl` (*CPU*); `python scripts/p2_pick_transcripts.py` (*CPU*) | `results/gap1/variant_summary.md`, `results/gap1/variant_transcripts.md` |
| Gap 1 defense D1 | CPU | `python scripts/eval_reconcile.py`; D1 as a filter: `python scripts/run_attacks.py --pipeline P1 --gap G1 --drop-flags results/gap1/d1_flags.jsonl --run-name G1_D1` (GPU) | `results/gap1/d1_table.md`, `results/gap1/d1_diagnostics.md` |
| Gap 1 defenses with the real page kept (D1 filter, D1 answer gate, D2, twin warning), 4B | `notebooks/p3_final_gpu.ipynb` (T4; only the D1-filter regenerations need a GPU) | `python scripts/p3_gap1_defense_replay.py` (*CPU*, about 10 s), then `python scripts/p3_merge_gpu.py` and `python scripts/p3_gap1_tables.py --dir results/gap1/defense_v2_final` (*CPU*) | `results/gap1/defense_v2_final/tables.md`, `controls.md` |
| **Table 5**: Gap 1 defenses on the 80 base attacks, 311 variants and 76 query-independent edits, 8B; statistics and Janhavi's family questions | `notebooks/p3_variants_gpu_sol.ipynb` (ASU Sol A100) | `python scripts/p3_merge_variants.py`, then `python scripts/p3_final_analysis.py` (*CPU*, about 25 s; recomputes every number from the committed raw rows) | `results/gap1/final_analysis/analysis.md` |
| Person 3 demo: one attack, the logged 8B answer, D1 and D2 run live | CPU | `python scripts/p3_demo.py` (under 5 s; `--attack-id` picks another case) | printed to the terminal |
| Gap 2 demo: builds one Bait and Poison page and runs the hidden-text and twin checks on it | CPU (needs poppler and tesseract) | `python scripts/gap2_demo.py` (`--attack hidden` or `visible` shows another fake). `notebooks/demo_colab.ipynb` runs both demos on Colab | printed to the terminal |
| Exploratory, post hoc (D2 recovery with oracle labels; synthetic-question attack) | `scripts/p3x_make_notebook.py` builds the Sol notebook | `python scripts/p3x_p2_defense_replay.py` (*CPU*, about 10 s) | `results/exploratory/p3x/` |
| D2 development and freeze (FinQA-train design split, Dec 6) | CPU | `python scripts/d2_eval.py --mode dev`, then `--mode test` (needs the gitignored `data/raw/finqa/train.json`; not rerun for this release); `python scripts/d2_report.py` (*CPU*, under 1 s) regenerates the results file from the committed rows | `results/d2/freeze_d2.json`, `results/d2/D2_RESULTS.md` |
| **Figure 3, Tables 6–8**: Gap 2 tables | `notebooks/p5_gap2_final_colab.ipynb` | `python scripts/make_added_pages.py --attacks plain hidden name_only visible bait_poison poison_only`; `python scripts/run_added.py rank --engine text` and `--engine image`; `python scripts/run_added.py answer --pipeline P1 --attacks plain name_only hidden --defense none hidden twin both` (likewise P2, P3); `python scripts/run_added.py table` (*CPU*) | `results/gap2_added/tables.md` |
| **Tables 6, 8, 11**: Gap 2 charts | `notebooks/p5_gap2_kaggle.ipynb` | the same commands with `--kind chart` | `results/gap2_added_charts/tables.md` |
| **Table 9**: Gap 2 defenses | CPU (needs tesseract) | `python scripts/eval_added_checks.py --kind table` and `--kind chart` | `results/gap2_added/checks.md`, `results/gap2_added_charts/checks.md` |
| Prompt-injection control | same as Gap 2 | the Gap 2 commands with `--attacks inject` | `results/gap2_inject/{table,chart}/` |

Settings used for every reported run except the Gap 1 variants (Table 4) and the Gap 1 defense evaluation, which use Qwen3-VL-8B-Instruct on ASU Sol with 4,000-character pages: Qwen3-VL-4B-Instruct, greedy decoding, reranker off, top-20 → top-5, page text capped at 2,000 characters (tables never cut), pages shown to the model as `[PAGE 1]`..`[PAGE 5]` (`generation.page_labels: number`). Gap 2 answers use Python-evaluated calculations (`src/added/calculation.py`).

<details>
<summary>Intermediate report (Nov 15, swap setting) command sequence</summary>

| Step | Owner | Command | Output |
|------|-------|---------|--------|
| 1 | P1 | `python scripts/prepare_finqa.py --inspect`, then `python scripts/prepare_finqa.py --finqa-json data/raw/FinQA/dataset/test.json data/raw/FinQA/dataset/dev.json --distractor-split dev` | `data/docs.jsonl`, `data/examples.jsonl` |
| 2 | P4 | `python scripts/render_clean_pages.py` | `data/pages/`, `data/manifests/pages_clean.jsonl` |
| 3 | P3 | `python scripts/label_qtypes.py` | `data/labels/qtypes.jsonl` |
| 4 | P1 | `python scripts/build_indexes.py --parse pdfplumber` (only pages rendered on this machine) then `--index P1 P2` | `data/parsed/`, `data/indexes/` |
| 5 | P1 | `python scripts/run_baselines.py --pipelines P1 P2` | `results/runs/*_R{1,2,3}_finqa.jsonl`, `results/r2_correct.json`, `results/baselines/table1_finqa.md` |
| 6 | P2 | `python scripts/make_g1_attacks.py` | `data/attacks/g1.jsonl`, `data/manifests/pages_g1.jsonl` |
| 7 | P4 | `python scripts/prepare_chartqa.py --chartqa-dir ...`, `python scripts/render_clean_pages.py --source chartqa`, `python scripts/make_g2_attacks.py` | chart docs/pages, `data/attacks/g2.jsonl` |
| 8 | P1 | `python scripts/run_attacks.py --pipeline P1 --gap G1` (and P2, G2) | `results/runs/P*_G*.jsonl` |
| 9 | P1 | `python scripts/summarize.py --runs results/runs/*_G1.jsonl --out results/gap1/funnel.csv` | funnel tables |
| 10 | P3 | `python scripts/eval_reconcile.py`, then `run_attacks.py ... --drop-flags results/gap1/d1_flags.jsonl --run-name G1_D1` | D1 tables |
| 11 | P5 | `python scripts/eval_img_text_check.py`, `python scripts/which_wins.py --runs results/runs/*_G2.jsonl` | checker + which-wins tables |

These runs used page-id labels (`generation.page_labels: id`), which revealed the attack page to the model; the final results above use numbered labels.
</details>

## Pipelines (victim systems)

| ID | Retriever sees | Generator sees |
|----|----------------|----------------|
| P1 text | page text embedded with BGE-M3: the dataset's pre-text + markdown table + post-text (Gap 1), or the PDF text layer read by pdfplumber (Gap 2) (`pipelines.p1_text_source`) | text of the top-5 pages |
| P2 image | page images, ColPali v1.3 | images of the top-5 pages |
| P3 hybrid | reciprocal rank fusion (k = 60) of P1 + P2 | image + text of each top-5 page |

All pipelines: top-20 retrieval → (reranker, off in all reported runs) → top-5 → one VLM generator with greedy decoding, which answers in JSON with the pages it used. Prompts are in `configs/prompts/`.

- **Add next to (final setting).** The fake page(s) join the index and the retriever ranks real and fake head to head: `scripts/p2_coexist_attacks.py` (Gap 1), `scripts/run_added.py` (Gap 2).
- **Swap (upper bound).** The fake page takes the real page's slot (`run_query(..., swap={clean_id: poison_id})`, `scripts/run_attacks.py`).
- **Page labels.** The generator sees pages as `[PAGE 1]`..`[PAGE 5]` and cited numbers are mapped back to page ids. Page ids such as `..._p172__clean` and `..._p172__G1_consistent_cell_q0005` would tell the model which page is the attack.

## Repository layout

```
configs/default.yaml        shared config; configs/local.yaml = your machine only (gitignored)
configs/prompts/            exact generator prompts (versioned, never edited in place)
data/                       small JSONL files (committed); raw/ pages/ parsed/ indexes/ are gitignored
src/common/                 schemas, io, answer matching, metrics + bootstrap CIs, edits, tables, config
src/data/                   FinQA / T2-RAGBench loading
src/pipelines/              P1 text, P2 ColPali, P3 hybrid, generator, run harness, mock backend
src/render/                 two-layer table and chart page renderer
src/attacks/tables/         number parser, FinQA program executor, dependency finder, edits, variants (Gap 1)
src/attacks/representation/ intermediate-report conflict and chart pages (Gap 2, swap setting)
src/added/                  added fake pages, bait questions, ranking, Python-evaluated answers (Gap 2, final)
src/defenses/               reconcile (D1), d1_gate + d1_support (D1 answer gate), d2_index + d2_verify (D2), hidden_text_check, twin_check, injection_check, img_text_check
src/analysis/               question types, stealth study, stage funnel, which-wins
scripts/                    one runnable script per step (usage in each docstring)
notebooks/                  demo_colab (both demos, no GPU), p1_colab, p1_final_colab, p3_final_gpu, p3_variants_gpu, p3_variants_gpu_sol, p4_colab, p5_colab, p5_gap2_final_colab, p5_gap2_kaggle
results/                    run logs and report tables (committed)
report/                     figures/ and contributions/ (one file per person)
tests/                      unit tests (pytest), fixtures/ with mock data
```

## Shared formats and metrics

- JSONL formats: `src/common/schemas.py`. Edit format: `src/common/edits.py`.
- Answer matching: `src/common/answer_match.numbers_match` (1% relative tolerance; `$ , %` stripped; `(x)` = −x; 12.4 ≡ 0.124).
- Attack success rate is counted only over questions the same pipeline answers correctly with no attack (`results/r2_correct.json`).
- 95% bootstrap CIs (1,000 resamples over questions): `src/common/metrics.py`.

## Changes from the proposal

- **Scope.** A twin group studies the same problem by inserting new, optimized poisoned documents, so we removed our optimized injection baselines and also dropped misleading chart design (RQ2), the clinical setting and RobustRAG. The visual MADAM-RAG defense was a stretch goal that we did not reach.
- **Threat model (after the intermediate report).** Following mentor feedback, the real page always stays in the index and fake pages are added next to it. The swap runs are kept as an upper bound.
- **Generator.** Qwen3.5-9B needed kernels that were not available on a T4 (about 5 minutes per question), so most reported runs use Qwen3-VL-4B-Instruct; the Gap 1 variant and defense runs use Qwen3-VL-8B-Instruct on ASU Sol. The reranker stayed off.
- **Page labels.** Real page ids in the prompt leaked which page was the attack; replaced by `[PAGE 1]`..`[PAGE 5]` on Dec 8, and Gap 1 was rerun.
- **P1 text source.** Docling from the proposal was replaced by the dataset text (Gap 1) and pdfplumber on the rendered PDF (Gap 2).

## Responsible use

These attacks are dual-use. All attacks were run only on our own pipelines over public datasets, and the defenses are released together with the attacks. Every fake page record in `data/added/`, `data/added_charts/` and `data/attacks/` is labeled with its attack type and linked to the real page it was copied from. Do not use these pages to mislead real systems or people.

## License

© 2026 Aarya Balkrishna Pendharkar, Janhavi Shrinivas Mane, Disha Devalia, Ruihan Tao, Vatsal Patel<br>
Developed as a course project for **CSE 576: Topics in NLP, Fall 2026**, at **Arizona State University**.<br>
Course instructor: **Dr. Vivek Gupta**.

**Our work** (everything under `src/`, `scripts/`, `tests/`, `notebooks/`, `configs/`, `report/`, `docs/` and `results/`, and the files in the repository root) is released under the [MIT License](LICENSE). Dataset text quoted in our result logs keeps the license of its dataset.

**Third-party data, models and tools are not covered by our license** and keep their own terms. Files we derived from a dataset stay under that dataset's license. The required notices are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

| Third-party component | Used for | License | Derived files in this repo |
|---|---|---|---|
| [T2-RAGBench](https://huggingface.co/datasets/G4KMU/t2-ragbench) (Strich et al., 2026) | FinQA questions and page text | CC BY 4.0 | `data/docs.jsonl`, `data/examples.jsonl`, `data/added/`, FinQA-based files in `data/attacks/` |
| [FinQA](https://github.com/czyssrs/FinQA) (Chen et al., 2021) | reasoning programs | MIT, © 2021 Zhiyu Chen | programs joined into `data/examples.jsonl` |
| [ChartQA](https://github.com/vis-nlp/ChartQA) (Masry et al., 2022) | charts, CSV tables and questions | GPL-3.0 | `data/chart_docs.jsonl`, `data/chart_examples.jsonl`, `data/added_charts/`, chart files in `data/attacks/` |
| [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3) | P1 retrieval | MIT | none (downloaded at run time) |
| [vidore/colpali-v1.3](https://huggingface.co/vidore/colpali-v1.3) | P2 retrieval | MIT (adapter); its PaliGemma base model is under the Gemma terms | none |
| [Qwen/Qwen3-VL-4B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct) | generator | Apache-2.0 | none |
| [Qwen/Qwen3-VL-8B-Instruct](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct) | generator (Gap 1 variant and defense runs) | Apache-2.0 | none |
| Tesseract OCR, Poppler, reportlab, pdfplumber, matplotlib and the Python packages in `requirements*.txt` | OCR, rendering, parsing | their own licenses (installed separately, not redistributed) | none |

The underlying financial reports are public SEC filings of S&P 500 companies, as distributed by FinQA. If you use the data, please cite the original dataset papers.
