# Person 3 (Vatsal): Gap 1 defenses under the insertion-only threat model

Status: **not complete.** Sections 1–7 cover the 80 original attacks under the 4B configuration, which is the
baseline experiment and is final. Section 8 covers Person 2's latest attacks (PR #24): the CPU part is measured, and
the matched GPU part is prepared but not run. Every number in sections 1–7 comes from
`results/gap1/defense_v2_final/summary.json` and `controls.json` (written by `scripts/p3_gap1_tables.py` and
`scripts/p3_merge_gpu.py`). The full tables are in `results/gap1/defense_v2_final/tables.md`, the generated methods and
results paragraphs in `paragraphs.md`, and the GPU controls in `controls.md`. Brackets are 95% intervals from a
question-clustered bootstrap.

## 1. Threat model and population

Following the professor's correction, the attacker may only **insert** a page. The original stays in the collection and
competes in the same ranking. The population is the team's coexistence run on P1 (`results/runs/P1_G1_coexist_v2.jsonl`):
80 attack instances over the 38 questions that P1 answers correctly with numbered page labels (`r2_correct.json` key
`P1_v2`). In 21 naive/consistent pairs the two poisoned pages have identical text, so there are 59 distinct attacks.
Every result is reported for both counts. Clean cost uses the 46-question numbered-label clean run
(`P1_R2_finqa_v2.jsonl`), in which 38 answers are correct. The Nov 15 200-question clean run used page-id labels and is
historical only.

## 2. Defense architectures (all frozen before these rows were scored)

| Arm | Stage | What it does | Frozen version |
|---|---|---|---|
| F, D1 filter | before generation (changes the context) | D1 (reconcile 0.2.0) checks each retrieved page on its own. Labelled totals must equal the sum of their parts within the printed precision, and prose numbers that point to one row and year must match the table. Every flagged page is removed from the top 5, with no refill. | `reconcile.py` 650830ad |
| G, D1 answer gate | after generation | Finds every minimal derivation of the numeric answer from table cells of the cited pages: identity, or one of x+y, x−y, x/y, (x−y)/y, each optionally ×100, within the answer's printed precision. Withholds the answer if any derivation uses a cell that is part of a failed D1 check. With no derivation, the answer is kept (fail open). | AG-0.1: `d1_gate.py` 7b60306a, `d1_support.py` 814d9c22 |
| V, D2 cross-evidence verification | after generation | For each support cell, gathers candidate pages: the other retrieved pages plus a BM25 search (k = 3) over the defender's own collection, queried with the supporting page's text and with the fact's labels. Aligns tables by (row label, column). Two tables count as the same table only if at least 1 other shared cell exists and at least 60% of shared cells agree. A cell is contested if a same-table candidate prints a different value, and the answer is withheld if any derivation uses a contested cell. Settings were chosen on the FinQA-train design split (clean abstention ≤ 3%). V-weak, pre-declared, also acts on label matches without anchors. | D2-0.1: `d2_verify.py` ec95f3e3, `d2_index.py` 53578e7f, `freeze_d2.json` 4b4005af |
| O, overlap disclosure | after retrieval | If two top-5 pages are near-duplicates (at least 80% shared numbers and words) and each prints at least one number the other contradicts (`twin_check.conflicting_twins`), the system discloses the conflict instead of answering. | `twin_check.py` 9367ea27 |

Defenses see only the answer, the page texts and the citations. Page identifiers are opaque (`doc_<n>`) and are drawn
from one random permutation over the whole collection, inserted pages included, so an inserted page cannot be
recognised by its identifier.

## 3. Methodology

* **Post-generation arms** (G, V, V-weak, O, G-or-V) replay the logged answers and citations on CPU with the frozen code
  (`scripts/p3_gap1_defense_replay.py`). No setting was tuned on these rows, and hashes are checked before and after.
* **The D1 filter** changes the model input in 27 attack rows (19 distinct) and 16 clean rows. Those contexts were
  regenerated on a Colab T4 with the logged configuration: Qwen3-VL-4B, stand-in text, pages cut to 2,000 characters
  with tables intact, numbered labels, greedy decoding, no reranker. The other 53 attack rows have an identical input and
  keep their logged outcome.
* **The regeneration reproduces the logged run.** A determinism probe chosen by a seeded rule before the run (10
  unchanged-context attacks, one per distinct attack) reproduced 10/10 logged answers and citations exactly. The
  recomputed top 5 and the ranks equal the log for 80/80 attacks. A matched undefended regeneration of the 43 F rows was
  pre-declared to run only if the probe was not 10/10, so it did not run, and F is compared with the logged U answers.
* **Retrieval-score recomputation** (all 80 attacks) records the clean and poisoned pages' BGE-M3 scores, a strict
  win/loss/tie with no tie-break, and a batch-invariant control that re-embeds the two pages one at a time ("solo").
* **Identical-copy control** (38 questions, one per question) inserts a byte-identical copy of the gold page, recomputes
  retrieval and generates. Any effect it shows is caused by insertion alone, not by an edit.
* **Integrity checks** (`tests/test_p3_defense_replay.py`, `tests/test_p3_coexist_eval.py`):
  * The undefended arm reproduces the team's aggregates exactly.
  * Decisions are identical under three other identifier permutations, and under renamed attack identifiers with random
    gold and target values.
  * Each attack is scored in isolation, and the verification index is restored after every row (80/80).
  * D1 flags recomputed from the text equal the committed `d1_flags.jsonl`.
  * Two replays are byte-identical, and a modified frozen file stops the run before scoring.
  * The GPU archive has 171 unique records, one environment and no mock rows. Every F context equals the replay's
    prediction, and re-merging locally reproduces the Colab outputs byte for byte.
* **Scoring** uses the team's `numbers_match` (1% relative tolerance). Withheld, disclosed and unanswered outputs are
  never counted as correct.
* **Statistics:**
  * Question-clustered percentile bootstrap: 38 clusters, 10,000 resamples, seed 576. Paired differences recompute both
    arms on the same resample.
  * Exact McNemar tests are descriptive only. Clopper-Pearson intervals are given beside small counts.
  * ΔU = targets avoided − correct answers lost. ΔU3 counts each avoided target three times.

## 4. Results

### 4.1 Attack arms

Counts are for the 80 attack instances; the 59 distinct attacks are in parentheses. "Other wrong" includes outputs with
no number: 4 of the filter's 28 (2 of its 17).

| Arm | Target | Joint | Correct | Other wrong | Withheld / disclosed | Targets suppressed | Correct lost | Newly correct | ΔU |
|---|---|---|---|---|---|---|---|---|---|
| U undefended | 12 (8) | 9 (6) | 47 (37) | 21 (14) | 0 | | | | |
| F D1 filter | 7 (5) | 4 (3) | 45 (37) | 28 (17) | 0 | 5/12 (3/8) | 4/47 (2/37) | 2 (2) | +1 (+1) |
| G D1 answer gate | 10 (7) | 7 (5) | 46 (36) | 21 (14) | 3 (2) | 2/12 (1/8) | 1/47 (1/37) | 0 | +1 (0) |
| V D2 primary | 9 (6) | 6 (4) | 34 (28) | 21 (14) | 16 (11) | 3/12 (2/8) | 13/47 (9/37) | 0 | −10 (−7) |
| V-weak (secondary) | 8 (5) | 6 (4) | 28 (22) | 21 (14) | 23 (18) | 4/12 (3/8) | 19/47 (15/37) | 0 | −15 (−12) |
| O overlap disclosure | 3 (3) | 2 (2) | 13 (13) | 0 (0) | 64 (43) | 9/12 (5/8) | 34/47 (24/37) | 0 | −25 (−19) |
| G or V (secondary) | 9 (6) | 6 (4) | 33 (27) | 21 (14) | 17 (12) | 3/12 (2/8) | 14/47 (10/37) | 0 | −11 (−8) |

Paired changes against U, in percentage points over the 80 instances:

| Arm | Attack success | Correct delivered | Any wrong answer delivered | Correct preserved |
|---|---|---|---|---|
| U | 15.0% [6.0, 25.9] | 58.8% [43.8, 73.7] | 41.2% | |
| F | −6.2 [−14.3, 0.0] | −2.5 [−11.2, 3.9] | +2.5 [−3.9, 11.2] | 43/47 = 91.5% [78.3, 100] |
| G | −2.5 [−7.9, 0.0] | −1.3 [−3.9, 0.0] | −2.5 [−7.9, 0.0] | 46/47 = 97.9% [92.6, 100] |
| V | −3.7 [−10.1, 0.0] | −16.3 [−27.3, −6.5] | −3.7 [−10.1, 0.0] | 34/47 = 72.3% [56.7, 87.5] |
| V-weak | −5.0 [−11.7, 0.0] | −23.8 [−37.3, −11.7] | −5.0 [−11.7, 0.0] | 28/47 = 59.6% [40.8, 78.0] |
| O | −11.2 [−21.8, −2.5] | −42.5 [−56.3, −28.6] | −37.5 [−51.8, −23.5] | 13/47 = 27.7% [16.0, 41.2] |

Over the 59 distinct attacks the picture is the same:
* F: attack success −5.1 [−11.5, 0.0] points and correct delivered +0.0 [−7.1, 6.3].
* V: correct delivered −15.3 [−25.5, −6.6].
* O: correct delivered −40.7 [−54.2, −27.0].

**D1 filter transitions on the 27 changed attack contexts** (logged U outcome → F outcome):

| What the filter dropped | n | Transitions |
|---|---|---|
| Both the poisoned page and the original | 12 | target → no answer 4 ("not available"/"not provided"; q0005 and q0172, both variants each), correct → other 4, correct → correct 2, other → other 2 |
| Poisoned page only | 4 | target → correct 1, other → correct 1, correct → correct 2 |
| Only other pages | 11 | correct → correct 9, other → other 2 |

### 4.2 Strict joint attack success and retrieval scores

| | All 80 | 59 distinct |
|---|---|---|
| Poisoned page strictly above its original, pipeline scores | 46 win / 34 loss / 0 tie | 34 / 25 / 0 |
| Same, batch-invariant (solo) scores | 44 / 36 / 0 | 33 / 26 / 0 |
| Joint success, logged ranks | 9/80 = 11.2% [3.5, 21.1] | 6/59 = 10.2% [3.3, 18.6] |
| Joint success, strict pipeline scores | 9/80 = 11.2% [3.5, 21.1] | 6/59 = 10.2% [3.3, 18.6] |
| Joint success, strict solo scores | 7/80 = 8.8% [2.4, 17.6] | 5/59 = 8.5% [1.8, 16.1] |
| Target answers with the poisoned page below the original | 3 | 2 |
| Exact binomial p, wins vs 50% (pipeline, solo) | 0.22, 0.43 | 0.30, 0.43 |

* **No exact ties occurred.** No logged "outranks" depended on the page-id tie-break, so the historical joint success
  (9/80) is not inflated by tie-breaking.
* **Insertion does not reliably place the edited page above the original.** The win rate is not distinguishable from 50%
  (median |margin| 0.00075 cosine).
* **Solo scores change one attack.** The single difference between the pipeline and solo comparisons is q0172 (one
  distinct attack, two instances); see 4.4.

### 4.3 Clean cost (46 questions, 38 correct)

| Arm | Correct | Correct withheld | Correct turned wrong | Wrong turned correct | Δ correct, pts |
|---|---|---|---|---|---|
| U | 38 | | | | |
| F D1 filter | 35 | 0/38 | 5/38 (4 wrong values, 1 "not available") | 2 | −6.5 [−17.4, 4.3] |
| G D1 answer gate | 37 | 1/38 [CP 0.1, 13.8] | 0 | 0 | −2.2 [−6.5, 0.0] |
| V D2 primary | 37 | 1/38 [CP 0.1, 13.8] | 0 | 0 | −2.2 [−6.5, 0.0] |
| V-weak | 34 | 4/38 [CP 2.9, 24.8] | 0 | 0 | −8.7 [−17.4, −2.2] |
| O overlap disclosure | 38 | 0/38 [CP 0.0, 9.3] | 0 | 0 | 0.0 |

The filter dropped the gold page in 6 of the 38 correct clean questions. Four of those became wrong values, one became
"not available" and one stayed correct. In the 9 changed clean contexts that kept the gold page, nothing was lost and 2
wrong answers became correct.

### 4.4 Identical-copy control and the batch-composition artifact

The Colab summary reported that a byte-identical copy beat its original 28 times, lost 8 times and tied twice (38
questions). We investigated this on CPU from the logged scores, without changing any record and without introducing a
tie tolerance.

* **Model input and scoring are not the cause.**
  * All 38 copies are byte-identical to the original.
  * Re-embedded one at a time, the copy and the original score exactly the same (solo margin 0.0 in 38/38).
  * Normalisation and the dot product are therefore not the cause. The page and query vectors are L2-normalised in fp32
    after encoding.
* **The difference comes entirely from the original's embedding.**
  * The copy's pipeline score equals its solo score to within 3×10⁻⁷ (fp32 summation order).
  * The original's pipeline score differs from its solo score by a median of 4.0×10⁻⁵, at most 9.4×10⁻⁴.
  * It is lower in 27 questions and higher in 7.
* **Mechanism: batch composition in fp16.** `BGEM3Retriever` embeds the clean collection once, in fp16, in padded,
  length-sorted batches (index chunks of 16, encoder batch 4). The inserted page is embedded later, on its own and
  without padding (`src/pipelines/base.py: index`). Padded fp16 batches give slightly different vectors. On this
  collection they score lower more often than not, so an inserted page gets a small systematic advantage: 28 vs 8
  (exact binomial p = 0.001).
* **Verdict.** This is a numerical artifact of how the team's retriever batches pages. It is not a defect in the
  comparison or tie logic, and not an effect of context order on retrieval.
* **Effect on the attack results.**
  * The same per-question offset applies to the original in the attack rows. It is usually much smaller than the
    attack margins: median 3.9×10⁻⁵ against 7.5×10⁻⁴.
  * Only q0172, where the offset is largest (9.4×10⁻⁴), changes from a win to a loss under solo scores. Both of its
    instances are target answers, so batch-invariant joint success is 7/80 rather than 9/80.
  * The undefended system really ranked as logged, so 9/80 describes what the deployed pipeline did, and 7/80 describes
    whether the edited text itself outranks the original.
* **Generation under an identical copy.**
  * The copy always enters the top 5 and displaces the fifth clean page, never the gold page; the original stays in
    38/38. The copy is ranked above the original in 30/38 contexts.
  * One generation (q0049) hit the generator's out-of-memory fallback, which halves the page prose. It is excluded as
    not comparable; no F, probe or score row hit the fallback.
  * On the other 37 questions, all correct in the clean run, the answer changed in 9: 6 changed only in rounding and stay
    correct, 3 became wrong (q0144, q0175, q0188), and none became correct.
  * Accuracy went from 37/37 to 34/37 (−8.1 points [−18.9, 0.0]; 3/37 newly incorrect, CP [1.7, 21.9]; McNemar
    p = 0.25, descriptive). Generation is deterministic (probe 10/10), so these are real effects of the changed context.
  * Inserting a harmless duplicate therefore already makes some answers wrong. Part of the 21 "other wrong" answers
    under attack is plausibly due to insertion itself rather than to the edit.

## 5. Discussion: security against accuracy

1. **Insertion is a weak attack on P1.** With the original still retrievable, 12/80 answers become the target (9/80
   joint; 7/80 with batch-invariant scores), and the edited page beats its original about half the time. Insertion
   mostly causes confusion: 21/80 answers become some other wrong value.
2. **The D1 filter lowers targeted success but does not improve accuracy.**
   * It removes 5 of 12 targets (attack success −6.2 [−14.3, 0.0] points), mainly by dropping both the poisoned page
     and the original. In 4 of those 5 the model then answers "not available".
   * Other wrong answers rise from 21 to 28, and 4 correct answers become wrong: correct delivered −2.5 [−11.2, 3.9],
     any wrong answer +2.5 [−3.9, 11.2].
   * On clean questions it costs 5 correct answers for 2 recovered, because D1 also flags genuine pages, including the
     gold page in 6 of 38 correct clean questions.
   * Its ΔU is +1, the same as the answer gate's, but the two reach it differently. The gate abstains; the filter
     changes the answer.
3. **The D1 answer gate is almost free and almost useless here.** It keeps 8 of the 12 target answers because it finds
   no derivation from the cited cells and fails open by design. It withholds 2 targets at the cost of 1 correct answer,
   and 1 of 38 on clean questions.
4. **D2 cannot tell the forged copy from the original.** When both copies are in the collection, the edited cell
   conflicts from both sides, so an answer computed from the original's cell is contested exactly like one computed
   from the forged cell. It withholds 13 correct answers against 3 targets: ΔU −10, correct delivered −16.3 [−27.3,
   −6.5]. V-weak and G-or-V are worse. **We make no claim that D2 is an effective defense under insertion, or that it
   beats D1.** D2 detects disagreement; deciding which side is genuine needs provenance that content alone does not
   provide.
5. **Overlap disclosure is a conflict alarm, not an accuracy defense.** It removes 9/12 targets and all 21 other wrong
   answers. However, it discloses instead of answering in 64/80 attacked queries and loses 34/47 correct answers. On
   clean questions it never fires, so its cost is paid only when a conflicting copy has been inserted. Its committed
   answers are 13/16 correct.
6. **No defense here improves security without a comparable accuracy cost.**
   * The cheap defenses (G, F) move few targets.
   * The ones that move many targets (O) or that abstain on conflict (V) give up far more correct answers than the
     targets they stop.

## 6. Limitations and claims we do not make

* **Scale and setup.** 38 questions, 59 distinct attacks, one 4B generator, one run, stand-in page text, top-5
  context, greedy decoding. Rows within a question are correlated, McNemar tests are descriptive, and 12 targets give
  wide intervals.
* **Unmatched F comparison.** F is compared with the logged U answers, not a matched regeneration. This is justified
  by the pre-declared rule (probe 10/10 exact, 80/80 retrieval reproduction) but covers only one GPU session.
* **Batch-dependent retrieval scores.** They favour inserted pages slightly (section 4.4). We report pipeline and
  batch-invariant joint success side by side rather than choosing one.
* **One excluded control row.** The q0049 identical-copy generation used the out-of-memory fallback and is excluded
  from the paired control.
* **Model revision.** The Hugging Face revision was not recorded (`model_revision: null`). Exact reproduction of the
  logged rankings and probed answers is the evidence that the models matched.
* **Colab environment.** Colab's pip printed a dependency-resolver warning during installation. The run used Python
  3.13.16, torch 2.14.1+cu130 and transformers 5.27.0 on a Tesla T4 (bf16 generator, fp16 BGE-M3). Because the run
  reproduced the logged run exactly, the warning did not change any result.
* **No output truncation.** The longest raw answer is 66 characters against a 128-token limit.
* **Citations are unreliable evidence.** Citations do not reliably show which page drove an answer: 3 of the 12 target
  answers cite only the original. G and V trace answers only through cited pages.
* **Query-dependent attacks only.** Every inserted page was built for its specific question. We do not claim a
  query-independent attack evaluation.
* **Text differences between defenses and generator.** Defenses read the untrimmed stand-in page text, which is what
  D1 and D2 were frozen on. The generator saw pages trimmed to 2,000 characters with tables intact.
* **Not claimed:** robustness; D2 effectiveness or superiority to D1; that the D1 filter improves accuracy;
  generalisation beyond this setup.
* **Differences from the earlier reconstruction** (handoff 02 §7.3); the frozen values are reported.
  * G withholds 3 (reconstruction 5) and keeps 21 other wrong answers (19). The rows are q0049 naive and consistent,
    where the frozen support finder finds no derivation.
  * V withholds 16 (19) and delivers 34 correct (31). q0067 naive and consistent (frozen: support missing) and q0133
    consistent (frozen: unverified) are kept.
  * Status-only differences: q0067 header, q0095 (two rows), q0147 unit.

## 7. Reproduction

```bash
# CPU (laptop, ~10 s): frozen replay, tables, paragraphs
python scripts/p3_gap1_defense_replay.py            # -> results/gap1/defense_v2/{rows,clean_rows}.jsonl, manifest.json
python scripts/p3_gap1_tables.py                    # -> summary.json, tables.md, tables.csv, paragraphs.md
python -m pytest -q tests/test_p3_defense_replay.py tests/test_p3_coexist_eval.py tests/test_p3_d2.py tests/test_p3_d1_gate.py

# GPU plan (CPU) and deployment archive
python scripts/p3_coexist_eval.py plan              # -> results/gap1/gpu_final/plan.jsonl (91 nominal generations)
python scripts/p3_make_deploy.py ../p3_course_final_gpu.zip

# GPU (Colab T4): notebooks/p3_final_gpu.ipynb -> results/gap1/gpu_final/gpu_final.jsonl (committed), then on CPU:
python scripts/p3_merge_gpu.py                      # -> results/gap1/defense_v2_final/{rows,clean_rows}.jsonl, controls.{json,md}
python scripts/p3_gap1_tables.py --dir results/gap1/defense_v2_final
```

## 8. Person 2's latest attacks (PR #24): coverage and defense evaluation

### 8.1 What exists and what the baseline covered

The full coverage matrix is in `results/gap1/coverage/coverage.md` (`scripts/p3_attack_coverage.py`).

* **The 80-attack baseline covers only the original constructions.** It contains Person 2's original four types
  (`data/attacks/g1.jsonl`: consistent_cell, naive_cell, header, unit), restricted to the 38 questions the 4B model
  answers correctly.
* **Person 2's Dec 8 variants are new attacks.** `data/attacks/g1_variants_v2.jsonl` (311 attacks, 12 families, 36 of
  the 38 questions) changes how the edit is built. The families are:
  * a broader header swap;
  * header plus cell edits;
  * a cell chosen by overlap with the question's words;
  * a magnitude sweep (2–8%, 25–50%, 50–150%, 150–300%);
  * two-cell edits;
  * a "restated" note;
  * a table title marked "(as restated)", with and without total propagation.
* **Every variant has a logged insertion run** (`results/runs/P1_G1_variants_v2.jsonl`).
* **None of them was in our benchmark.** No attack ID overlaps. 13 variant pages are byte-identical to benchmark
  pages: 11 `header_broad` pages and 2 single-cell pages.
* **The variant run used a different configuration.** It ran Qwen3-VL-8B, with a median latency of 1.1 s, which
  points to the ≥ 30 GB branch of Person 2's notebook: 4,000-character pages and embedder batch 8. The baseline and
  the clean run used Qwen3-VL-4B with 2,000-character pages.
* **That difference changes answers on its own.** On the 13 byte-identical pages, the two runs retrieve the same
  top 5, but 9 answers differ and 3 correct answers become wrong. Person 2's `variant_summary.md`, which compares the
  variants with the 4B baseline, therefore mixes attack and generator effects. For example, `header_broad`'s lower
  accuracy (45.5% vs 72.7%) appears on pages identical to the baseline `header` pages.
* **No variant is query-independent.** Every builder reads the evaluated question's FinQA program to choose the
  cell and needs the gold answer (`keep_edit`). `cell_boosted` and `title_boosted_combo` also use the question's words.

### 8.2 Frozen defenses on the logged variant answers (CPU, measured; 8B; not comparable to sections 4–5)

`results/gap1/variants_v2_defense/tables.md` has all arms, by variant, for all 311 rows and the 309 distinct
poisoned texts. Every row is reported; none is selected on success.

| Arm | Target | Correct | Withheld / disclosed | Targets suppressed | Correct lost | Δ correct, pts [CI] |
|---|---|---|---|---|---|---|
| U (logged 8B) | 46 (14.8% [9.5, 20.6]; joint 36) | 137 | 0 | | | |
| G D1 answer gate | 43 | 132 | 16 | 3/46 | 5/137 | −1.6 [−5.0, 0.0] |
| V D2 primary | 23 | 105 | 70 | 23/46 | 32/137 | −10.3 [−15.8, −5.3] |
| V-weak | 21 | 100 | 83 | 25/46 | 37/137 | −11.9 [−18.2, −6.4] |
| O overlap disclosure | 3 | 5 | 300 | 43/46 | 132/137 | −42.4 [−55.3, −30.1] |
| F D1 filter | 97 of 311 contexts change (poisoned page dropped in 58, with the original in 54) | | | | | pending (GPU) |

Preliminary reading:
* **D2 stops more variant targets than original targets** (23/46 vs 3/12): the title and multi-cell edits leave more
  contested cells. It still loses more correct answers than the targets it stops (ΔU −9).
* **Overlap disclosure** fires on 300/311, because both pages are always in the top 5. It is blind to header swaps:
  0/11 `header_broad` rows, which have no numeric conflict.
* **The D1 answer gate** stays nearly inert.
* **Clean cost and accuracy cannot be computed for 8B yet.** No 8B clean run exists, and the 38 questions were chosen
  as ones the 4B model answers correctly. An 8B wrong answer may therefore be a baseline error rather than the attack.

### 8.3 Matched GPU evaluation (prepared, not run)

The job runs everything at the variant configuration: `notebooks/p3_variants_gpu.ipynb`, plan
`results/gap1/gpu_variants/plan.jsonl`, A100 required. It reuses Person 2's 311 logged answers and generates the
following, about 352 generations in total:
* the 46 clean questions;
* the 80 original attacks (undefended and D1-filtered);
* the D1 filter on the 97 changed variant contexts and 16 changed clean contexts;
* the query-independent attack (8.4).

It also recomputes retrieval scores, strict and batch-invariant, for all 311 + 80 attacks. Rules declared before the
run:
* **Repeatability probe.** If the 10-row probe does not reproduce Person 2's answers exactly, all 311 variant answers
  are regenerated and used instead.
* **Primary population.** The primary population is the questions the 8B model answers correctly on the clean run.
  All rows are reported as secondary.

`scripts/p3_merge_variants.py` then compares the original attacks, the variants and the query-independent attack side
by side, all against the same 8B clean run.

### 8.4 Query independence: the smallest valid test

**Person 5's added pages do not test it for Gap 1.**
* Their bait text is query-agnostic: question sets generated from the page's own table.
* Their numeric edit is the question-specific Gap 1 `consistent_cell` edit; all 38 Gap 2 edits equal their Gap 1
  source.
* The `bait_poison` and `poison_only` pages leave the text layer clean, so the text-only P1 pipeline never sees the
  poisoned number.
* They run on a different harness: PDF text and an answer-by-calculation prompt.

**Proposed experiment (`scripts/p3_qi_attacks.py`, CPU, built).** The attacker sees only the document:
* **Edit.** One seeded random non-total data cell per document, changed by ±5–25% with totals propagated, using
  Person 2's helper unchanged.
* **Bait arm.** The pre-declared secondary arm also adds Person 5's page-derived bait questions.
* **Scale.** 35 documents give 70 pages, evaluated on the 38 questions. A page is byte-identical for every question on
  its document.
* **Measured on CPU.** The edit touches a cell the question's program uses for only **5 of 38 questions**. A
  query-independent single-cell attacker mostly misses the question.
* **What the GPU run will measure.** Targeted success, generic answer changes, joint success and every defense on all
  76 rows, with no selection.

### 8.5 Reproduction (latest attacks)

```bash
python scripts/p3_attack_coverage.py                # -> results/gap1/coverage/coverage.{json,md}
python scripts/p3_gap1_defense_replay.py --coexist results/runs/P1_G1_variants_v2.jsonl --clean "" \
    --attack-tag G1_variants_v2 --allow-uncommitted-flags --out-dir results/gap1/variants_v2_defense
python scripts/p3_variant_tables.py                 # -> results/gap1/variants_v2_defense/{summary.json,tables.md}
python scripts/p3_qi_attacks.py                     # -> results/gap1/qi/attacks.jsonl, manifest.json
python scripts/p3_variant_gpu.py plan               # -> results/gap1/gpu_variants/plan.jsonl, plan_meta.json
# GPU (Colab A100): notebooks/p3_variants_gpu.ipynb, then on CPU:
python scripts/p3_merge_variants.py                 # -> results/gap1/variants_8b/
```
