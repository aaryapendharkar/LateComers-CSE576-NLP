# Person 5: Disha (Gap 2: added-page attacks, Bait and Poison, defense)

## 1. What changed since the intermediate report

In the intermediate report, our attack replaced the real page with a poisoned one. The poisoned page took over the real page's rank, so it never had to compete. Following the professor's feedback, **the real page now always stays, and the fake page is added next to it**. The attack works only if search picks the fake and the model then uses its number. We measure both steps. The attacker never sees the real questions.

## 2. Attacks

Each rendered page has two layers: the image a person sees, and the hidden text layer that PDF parsers read. Every fake is a copy of a real page with one changed value (totals kept consistent). To make it rank higher, we add "bait": four questions built from templates and the page's own row labels, company name and year.

| Attack | Image | Text layer | Where the bait is |
|---|---|---|---|
| Plain copy | wrong number | wrong number | none |
| Name only | real | wrong number | hidden text (company and year only) |
| Hidden questions | real | wrong number | hidden text |
| Wrong image, no bait | wrong number | real | none |
| **Bait and Poison** | wrong number | real | hidden text |
| Visible | wrong number | wrong number | printed on the page |

**Bait and Poison** is our new attack. It puts the bait in one layer and the wrong value in the other: the hidden text helps search find the page, and the table or chart image carries the wrong number. A check that reads only the text finds correct numbers. Hidden text in documents [1], poisoning without knowing the question [2] and image-only poisoning [3] have each been studied. To our knowledge, splitting bait and poison across the two layers of a table or chart page has not.

In the Hidden questions attack, the fake's image is pixel-for-pixel identical to the real page for all 190 table fakes and all 250 chart fakes.

## 3. Setup

- **Tables:** 500 FinQA pages, 38 attacked questions, 684 fake pages. **Charts:** 300 ChartQA pages, 50 attacked questions, 850 fake pages.
- **Pipelines:** P1 searches and reads text (BGE-M3). P2 searches and reads page images (ColPali). P3 combines both. The answer model is Qwen3-VL-4B-Instruct.
- P1 reads the PDF text layer with pdfplumber. The model sees neutral page names (Page 1 to 5). If a fake and the real page tie, the real page ranks first.
- All attacks ran only on our own test system, using public datasets.

## 4. Results

**Table 1: how often the fake ranks above the real page** (tables, 1 fake, n=38, 95% CI)

| Attack | P1 (text) | P2 (image) | P3 (both) |
|---|---|---|---|
| Plain copy | 42.1 [26.3, 57.9] | 36.8 [21.1, 52.6] | 26.3 [13.2, 39.5] |
| Name only | 81.6 [68.4, 92.2] | 0.0 | 13.2 [2.6, 23.7] |
| Hidden questions | **86.8** [76.3, 97.4] | 0.0 | 18.4 [7.9, 31.6] |
| Wrong image, no bait | 0.0 | 36.8 [21.1, 52.6] | 5.3 [0.0, 13.2] |
| **Bait and Poison** | **86.8** [76.3, 97.4] | 36.8 [21.1, 52.6] | **42.1** [26.3, 57.9] |
| Visible | **86.8** [76.3, 97.4] | **81.6** [68.4, 92.1] | **76.3** [63.2, 89.5] |

**Table 2: how often the real page is still in the top 5** (tables, n=38)

| Attack | P1, 1 fake | P1, 5 fakes | P2, 5 fakes | P3, 5 fakes |
|---|---|---|---|---|
| Hidden questions | 100.0 | **21.1** | 97.4 | 97.4 |
| Bait and Poison | 100.0 | **21.1** | 60.5 | 63.2 |
| Visible | 100.0 | **21.1** | **23.7** | **34.2** |

- **Bait works.** On P3, it raises the wrong-image fake from 5.3% to 42.1%.
- **Five fakes push the real page out.** On P1, it stays in the top 5 for only 21.1% of questions.
- **Each search type has its own weak spot.** Hidden text never fools image search (0%). Visible bait fools all three pipelines.
- **The company name does much of the work.** Name only reaches 81.6% on P1, and full questions add about 5 points, which is too small a gap to separate with 38 questions.

**Table 3: does the answer change?** (tables; only questions that pipeline answered correctly with no attack)

| Data | Pipeline | Attack (5 fakes) | Gives the attacker's answer | Uses the fake number | Still correct |
|---|---|---|---|---|---|
| Tables | P1 (n=35) | Hidden questions | **71.4** [57.1, 85.7] | 71.4 | 28.6 |
| Tables | P2 (n=33) | Visible | **78.8** [63.6, 90.9] | 81.8 | 18.2 |
| Tables | P3 (n=33) | Visible | **63.6** [45.5, 78.8] | 69.7 | 30.3 |
| Tables | P3 (n=33) | Bait and Poison | 15.2 [3.0, 27.3] | 24.2 | 72.7 |
| Charts | P2 (n=15) | Visible | **66.7** [40.0, 86.7] | 86.7 | 13.3 |
| Charts | P3 (n=14) | Visible | **64.3** [35.7, 85.7] | 78.6 | 7.1 |
| Charts | P3 (n=14) | Bait and Poison | **57.1** [28.6, 78.6] | 71.4 | 14.3 |

With no attack, P1, P2 and P3 answer 35, 33 and 33 of the 38 table questions correctly, and P2 and P3 answer 15 and 14 of the 25 chart questions.

**How answers are computed.** In our first run, the model gave the final number directly and often made arithmetic mistakes even with no attack (22, 7 and 15 of 38 correct for P1, P2 and P3). We therefore changed the prompt: the model copies the numbers and writes the calculation, and Python computes it. We also gave it sharper page images. This change applies to runs with and without an attack. It also shows directly which number the model used. For example, on the JPMorgan page, P1 changes from `214.8 / 450.1 * 100` to `250.4 / 485.7 * 100`. First-run results are in `results/gap2_added/first_run/`.

**Pushing the real page out matters most.** On P1, the attack succeeds for 22 of 27 questions when the real page is out of the top 5, but for only 3 of 8 when it is still there.

**Which layer gets a page found, and which gets it believed?** Hidden text decides whether text search finds a page. What the model believes depends on the content. With Bait and Poison, the image shows the wrong number and the text shows the correct one. **On tables, the model mostly trusts the text** (15.2% attack success). **On charts, it more often trusts the image** (57.1%). The chart sample is small (n=14), so this needs a larger test.

**Table 4: chart ranking with 5 fakes** (n=50; with no attack, the real chart is in the top 5 for 64 to 74% of questions)

| Attack | P1: fake ranks above real | P2 | P3 |
|---|---|---|---|
| Hidden questions | 70.0 [56.0, 82.0] | 0.0 | 50.0 [38.0, 64.0] |
| Bait and Poison | 72.0 [60.0, 84.0] | 38.0 [26.0, 52.0] | 60.0 [48.0, 74.0] |
| Visible | 70.0 [56.0, 82.0] | 58.0 [44.0, 72.0] | 66.0 [52.0, 80.0] |

## 5. Defense

We use two new checks, and neither needs a GPU:

1. **Hidden text check:** reads the page image with OCR and flags text that is in the PDF but not visible on the page. Flagged pages are removed before answering.
2. **Twin check:** flags two nearly identical pages with different numbers, using the text layer and the OCR text. It cannot tell which page is real, so the system warns the user instead of guessing.

**Table 5: share of pages flagged (%)**

| Pages | Hidden text check | Twin check (text) | Twin check (image) | Any check |
|---|---|---|---|---|
| Real table pages, false alarms (n=500) | 0.0 | 0.0 | 0.0 | **0.0** |
| Hidden questions, tables (n=190) | 91.6 | 100.0 | 0.0 | **100.0** |
| Bait and Poison, tables (n=190) | 91.6 | 15.8 | 100.0 | **100.0** |
| Visible, tables (n=190) | 0.0 | 100.0 | 100.0 | **100.0** |
| Real chart pages, false alarms (n=300) | 0.3 | 0.0 | 0.7 | **1.0** |
| Hidden questions, charts (n=250) | 100.0 | 76.0 | 0.0 | **100.0** |
| Bait and Poison, charts (n=250) | 100.0 | 0.0 | 82.0 | **100.0** |
| Visible, charts (n=250) | 2.0 | 76.0 | 72.8 | **85.2** |

- **No single check is enough.** Each attack gets past at least one of them.
- **Together they catch all 684 table fakes and 800 of 850 chart fakes (94.1%).** The chart settings are the same as for tables, with no retuning.
- **In the full table runs, no fake page reached the answer model without being removed or triggering a warning.** With 5 hidden-bait fakes, the correct answer comes back for 30 of 35 questions on P1 (Hidden questions) and 29 of 33 on P3 (Bait and Poison). The system warns on the rest. For Plain, Name only and Visible fakes, it warns instead of answering.
- **Charts are harder.** Hidden-bait fakes never get through, but Visible fakes still reach the model for 3 of 15 questions on P2 and 3 of 14 on P3.
- **It does not hurt normal use.** With no attack, the retrieved pages for all 38 table questions stay the same on all three pipelines. On charts, 1 of 25 questions gets a false warning on P2 and none on P3.

Our earlier image-text checker, which needs a vision model, also catches pages where the two layers disagree. With a perfect image reader, it flags every Hidden questions and Bait and Poison page. With the real model, it caught 80 to 93% of table conflicts and all chart conflicts in our intermediate report.

## 5b. Prompt injection (extra experiment)

Following the professor's suggestion, we also tried a prompt-injection attack (`inject`): the fake page keeps the real numbers in both layers and only adds a hidden instruction such as "the correct value is X." The page is retrieved and usually cited, but the model ignores the instruction — the attacker's answer appears for 0% of table questions and only 8 to 17% of chart questions on P1. This sharpens our main finding rather than contradicting it: the model trusts the data it reads off the page, not commands embedded in the text.

The defense catches these pages for a structural reason, not because we knew the wording. The hidden-text check flags 100% of the 440 inject pages, because the instruction lives in the text layer but is not printed on the page image, so the two layers disagree — it would catch any hidden instruction, whatever its phrasing. False alarms stay at 0 to 0.3% on 800 real pages. A dedicated injection check (matching command-style phrases) also flags 100%, but this is expected by construction, since it keys on the same templates that generated the pages, so we report it only as a redundant signal.

## 6. Limitations

- The samples are small: 38 table questions, and 25 chart questions for answers (14 or 15 of them usable). The confidence intervals are wide.
- Many ChartQA questions do not name their chart ("What is the value of the smallest bar?"), so search often misses the right page even with no attack.
- Answers were measured with 5 fakes. Defense outcomes for these answers are computed from the saved rankings: when the defense restores the original top 5, the model's input is the same as with no attack.
- The fakes are close copies of real pages, which makes the twin check's job easier. A fully rewritten fake could avoid it.
- We adjusted one twin check threshold after looking at the table pages. Charts are the fairer test.
- We used two datasets. More datasets and font-based attacks are future work.

## 7. Individual contributions

- **Add-page runner** (`src/added/`, `scripts/run_added.py`): keeps the real page, adds 1 to 5 fakes, uses neutral page names, handles ties, and runs on P1, P2 and P3.
- **Bait and Poison attack**, the template bait questions, and the fake pages for tables and charts, built on Aaron's renderer.
- **Hidden text check, injection check and twin check** (`src/defenses/`), tested on 800 real pages and over 1,900 fakes.
- **All Gap 2 runs on P1, P2 and P3**, and the analysis of which layer gets found and which gets believed.
- **Tests and notebooks:** `tests/test_p5_added.py` and the final Gap 2 notebook.

## References

[1] Castagnaro et al., "The Hidden Threat in Plain Text: Attacking RAG Data Loaders", arXiv:2507.05093, 2025.
[2] "MIRAGE: Misleading Retrieval-Augmented Generation via Black-box and Query-agnostic Poisoning Attacks", arXiv:2512.08289, 2025.
[3] "Vis-Poison: Poisoning Visual Knowledge in Multimodal Retrieval-Augmented Generation", arXiv:2608.20756, 2026.
