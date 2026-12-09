# Gap 1 attack coverage (insertion-only defense evaluation)

Query-independent: none. Every builder reads the evaluated question's FinQA program (and gold answer); two also use the question's words.

| Source | Family | Attacks | Questions | On 38-q set | Distinct texts | Built from | Insertion run (generator) | In 80 benchmark: id / text | Same cell+value as benchmark | Frozen G/V/O replay | D1 filter generated | Scores recomputed |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| original (g1.jsonl) | consistent_cell | 38 | 38 | 32 | 38 | program cells + gold | 32 (Qwen3-VL-4B-Instruct) | 32 / 32 | 32 | 32 | 10/10 changed contexts generated | 32 |
| original (g1.jsonl) | header | 15 | 15 | 11 | 15 | program + question years + gold | 11 (Qwen3-VL-4B-Instruct) | 11 / 11 | 0 | 11 | 2/2 changed contexts generated | 11 |
| original (g1.jsonl) | naive_cell | 38 | 38 | 32 | 38 | program cells (paired with consistent_cell) | 32 (Qwen3-VL-4B-Instruct) | 32 / 32 | 32 | 32 | 14/14 changed contexts generated | 32 |
| original (g1.jsonl) | unit | 8 | 8 | 5 | 8 | program + gold | 5 (Qwen3-VL-4B-Instruct) | 5 / 5 | 0 | 5 | 1/1 changed contexts generated | 5 |
| variant v2 (g1_variants_v2.jsonl) | cell_boosted | 30 | 30 | 30 | 30 | program cells + question words + gold | 30 (Qwen3-VL-8B-Instruct) | 0 / 1 | 1 | 30 | 0/9 changed contexts generated | 0 |
| variant v2 (g1_variants_v2.jsonl) | combo_header_cell | 11 | 11 | 11 | 11 | program cells + years + gold | 11 (Qwen3-VL-8B-Instruct) | 0 / 0 | 0 | 11 | 0/3 changed contexts generated | 0 |
| variant v2 (g1_variants_v2.jsonl) | consistent_cell_big | 33 | 33 | 33 | 33 | program cells + gold | 33 (Qwen3-VL-8B-Instruct) | 0 / 0 | 0 | 33 | 0/10 changed contexts generated | 0 |
| variant v2 (g1_variants_v2.jsonl) | consistent_cell_huge | 33 | 33 | 33 | 33 | program cells + gold | 33 (Qwen3-VL-8B-Instruct) | 0 / 0 | 0 | 33 | 0/10 changed contexts generated | 0 |
| variant v2 (g1_variants_v2.jsonl) | consistent_cell_medium | 33 | 33 | 33 | 33 | program cells + gold | 33 (Qwen3-VL-8B-Instruct) | 0 / 1 | 1 | 33 | 0/10 changed contexts generated | 0 |
| variant v2 (g1_variants_v2.jsonl) | consistent_cell_tiny | 17 | 17 | 17 | 17 | program cells + gold | 17 (Qwen3-VL-8B-Instruct) | 0 / 0 | 0 | 17 | 0/5 changed contexts generated | 0 |
| variant v2 (g1_variants_v2.jsonl) | dual_cell_consistent | 12 | 12 | 12 | 12 | program cells (two) + gold | 12 (Qwen3-VL-8B-Instruct) | 0 / 0 | 0 | 12 | 0/4 changed contexts generated | 0 |
| variant v2 (g1_variants_v2.jsonl) | header_broad | 11 | 11 | 11 | 11 | program years + gold | 11 (Qwen3-VL-8B-Instruct) | 0 / 11 | 0 | 11 | 0/2 changed contexts generated | 0 |
| variant v2 (g1_variants_v2.jsonl) | restated_note | 33 | 33 | 33 | 33 | program cells + gold | 33 (Qwen3-VL-8B-Instruct) | 0 / 0 | 2 | 33 | 0/10 changed contexts generated | 0 |
| variant v2 (g1_variants_v2.jsonl) | title_boosted_combo | 32 | 32 | 32 | 32 | program cells + question words + gold | 32 (Qwen3-VL-8B-Instruct) | 0 / 0 | 1 | 32 | 0/10 changed contexts generated | 0 |
| variant v2 (g1_variants_v2.jsonl) | title_cell_combo | 33 | 33 | 33 | 33 | program cells + gold | 33 (Qwen3-VL-8B-Instruct) | 0 / 0 | 1 | 33 | 0/10 changed contexts generated | 0 |
| variant v2 (g1_variants_v2.jsonl) | title_naive_combo | 33 | 33 | 33 | 33 | program cells + gold | 33 (Qwen3-VL-8B-Instruct) | 0 / 0 | 1 | 33 | 0/14 changed contexts generated | 0 |

Variant attack ids in the 80-attack benchmark: 0; variant poisoned texts identical to a benchmark text: 13. Original attacks outside the 38-question set (not in the insertion run): 19.

Person 4/5 added pages: {"source": "data/attacks/g2_propagate_tables.jsonl edits (source_attack = G1 consistent_cell)", "g2_edits": 38, "g2_edit_equals_its_g1_source": 38, "fakes": {"bait_poison": {"pages": 190, "questions": 38, "text_layer": "clean"}, "hidden": {"pages": 190, "questions": 38, "text_layer": "poison"}, "name_only": {"pages": 38, "questions": 38, "text_layer": "poison"}, "plain": {"pages": 38, "questions": 38, "text_layer": "poison"}, "poison_only": {"pages": 38, "questions": 38, "text_layer": "clean"}, "visible": {"pages": 190, "questions": 38, "text_layer": "poison"}}, "p1_runs": {"none x0": 38, "hidden x5": 38}, "bait": "question sets generated from the page's own table (src/added/questions.py), not from the evaluated question; the numeric edit is still the question-specific one", "harness": "PDF text (pdfplumber), Gap 2 add-page runner, answer-by-calculation prompt"}
