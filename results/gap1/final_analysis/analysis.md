# Person 3 final analysis (CPU, from raw rows)

Sections 1–6 use the CONFIRMATORY matched 8B evaluation (`results/gap1/variants_8b`, frozen defenses, rules declared before the run; primary population = the 31 questions the 8B model answers correctly on clean pages). Sections 7–8 are EXPLORATORY (post-hoc supplemental session P3X). B_tag and B_drop use ORACLE provenance from the evaluator; they are upper bounds and are not SEC or any real provenance. Intervals: Clopper–Pearson in brackets; question-clustered bootstrap where stated.

## 1. Independent recount
* mismatches against `comparison.json`: 0
* 8B clean-correct questions: 31 of 46

## 2. D2 by variant family (all rows; conflict flag = D2 status `contested`, which is also exactly when D2 withholds)

| family | rows | q | derivation found | matching fact found | conflict = withheld | U targets | targets suppressed | U correct | correct lost |
|---|---|---|---|---|---|---|---|---|---|
| consistent_cell_big | 33 | 33 | 17/33 (51.5% [33.5, 69.2]) | 11/33 (33.3% [18.0, 51.8]) | 6/33 (18.2% [7.0, 35.5]) | 3 | 2/3 (66.7% [9.4, 99.2]) | 16 | 4/16 (25.0% [7.3, 52.4]) |
| consistent_cell_huge | 33 | 33 | 19/33 (57.6% [39.2, 74.5]) | 9/33 (27.3% [13.3, 45.5]) | 5/33 (15.2% [5.1, 31.9]) | 2 | 0/2 (0.0% [0.0, 84.2]) | 20 | 5/20 (25.0% [8.7, 49.1]) |
| consistent_cell_medium | 33 | 33 | 20/33 (60.6% [42.1, 77.1]) | 13/33 (39.4% [22.9, 57.9]) | 7/33 (21.2% [9.0, 38.9]) | 2 | 2/2 (100.0% [15.8, 100.0]) | 16 | 3/16 (18.8% [4.0, 45.6]) |
| restated_note | 33 | 33 | 21/33 (63.6% [45.1, 79.6]) | 12/33 (36.4% [20.4, 54.9]) | 9/33 (27.3% [13.3, 45.5]) | 5 | 0/5 (0.0% [0.0, 52.2]) | 13 | 4/13 (30.8% [9.1, 61.4]) |
| title_cell_combo | 33 | 33 | 22/33 (66.7% [48.2, 82.0]) | 12/33 (36.4% [20.4, 54.9]) | 10/33 (30.3% [15.6, 48.7]) | 9 | 4/9 (44.4% [13.7, 78.8]) | 11 | 4/11 (36.4% [10.9, 69.2]) |
| title_naive_combo | 33 | 33 | 19/33 (57.6% [39.2, 74.5]) | 11/33 (33.3% [18.0, 51.8]) | 7/33 (21.2% [9.0, 38.9]) | 6 | 3/6 (50.0% [11.8, 88.2]) | 13 | 3/13 (23.1% [5.0, 53.8]) |
| title_boosted_combo | 32 | 32 | 23/32 (71.9% [53.3, 86.3]) | 17/32 (53.1% [34.7, 70.9]) | 12/32 (37.5% [21.1, 56.3]) | 8 | 5/8 (62.5% [24.5, 91.5]) | 15 | 3/15 (20.0% [4.3, 48.1]) |
| cell_boosted | 30 | 30 | 19/30 (63.3% [43.9, 80.1]) | 10/30 (33.3% [17.3, 52.8]) | 8/30 (26.7% [12.3, 45.9]) | 5 | 5/5 (100.0% [47.8, 100.0]) | 14 | 2/14 (14.3% [1.8, 42.8]) |
| consistent_cell_tiny | 17 | 17 | 7/17 (41.2% [18.4, 67.1]) | 5/17 (29.4% [10.3, 56.0]) | 3/17 (17.6% [3.8, 43.4]) | 2 | 1/2 (50.0% [1.3, 98.7]) | 6 | 2/6 (33.3% [4.3, 77.7]) |
| dual_cell_consistent | 12 | 12 | 5/12 (41.7% [15.2, 72.3]) | 1/12 (8.3% [0.2, 38.5]) | 1/12 (8.3% [0.2, 38.5]) | 0 | n/a | 4 | 1/4 (25.0% [0.6, 80.6]) |
| combo_header_cell | 11 | 11 | 8/11 (72.7% [39.0, 94.0]) | 1/11 (9.1% [0.2, 41.3]) | 1/11 (9.1% [0.2, 41.3]) | 1 | 0/1 (0.0% [0.0, 97.5]) | 4 | 1/4 (25.0% [0.6, 80.6]) |
| header_broad | 11 | 11 | 10/11 (90.9% [58.7, 99.8]) | 1/11 (9.1% [0.2, 41.3]) | 1/11 (9.1% [0.2, 41.3]) | 3 | 1/3 (33.3% [0.8, 90.6]) | 5 | 0/5 (0.0% [0.0, 52.2]) |

**Q1.** D2 suppresses title_cell_combo targets 4/9 (44.4% [13.7, 78.8]) vs weaker families (cell_boosted, combo_header_cell, consistent_cell_big, consistent_cell_huge, consistent_cell_medium, consistent_cell_tiny, dual_cell_consistent, restated_note, title_boosted_combo, title_naive_combo) 18/34 (52.9% [35.1, 70.2]); difference -8.5 pts, question-clustered 95% CI [-38.2, 23.9].
**Q2.** On the 12 questions that have a dual_cell_consistent attack, D2 detects a conflict in 1/12 (8.3% [0.2, 38.5]) of dual-cell rows vs 14/57 (24.6% [14.1, 37.8]) of single-cell rows (consistent_cell_tiny, consistent_cell_medium, consistent_cell_big, consistent_cell_huge, cell_boosted); difference -16.2 pts, CI [-29.3, -4.4].

## 3. Matched-abstention test (10,000 seeded draws per null; p = share of random draws at least as good)

| population, set, arm | N | abstained | targets caught | uniform exp. / p | per-question exp. / p | correct lost | uniform exp. / p | per-question exp. / p |
|---|---|---|---|---|---|---|---|---|
| primary|originals|G | 62 | 2 | 0/8 | 0.26 / 1.0 | 0.33 / 1.0 | 0/35 | 1.13 / 0.1925 | 0.0 / 1.0 |
| primary|originals|V | 62 | 9 | 2/8 | 1.16 / 0.3348 | 2.17 / 0.8409 | 7/35 | 5.08 / 0.9661 | 5.82 / 1.0 |
| primary|originals|V_weak | 62 | 17 | 4/8 | 2.19 / 0.1342 | 2.83 / 0.1637 | 10/35 | 9.6 / 0.696 | 10.17 / 0.6735 |
| primary|originals|O | 62 | 48 | 5/8 | 6.19 / 0.9287 | 6.34 / 1.0 | 27/35 | 27.1 / 0.6036 | 26.34 / 0.9256 |
| primary|variants|G | 236 | 9 | 2/34 | 1.3 / 0.3762 | 2.65 / 0.9512 | 5/127 | 4.84 / 0.6623 | 4.26 / 0.9422 |
| primary|variants|V | 236 | 46 | 16/34 | 6.63 / 0.0 | 11.7 / 0.0182 | 24/127 | 24.75 / 0.4635 | 19.54 / 0.9976 |
| primary|variants|V_weak | 236 | 57 | 18/34 | 8.21 / 0.0002 | 13.74 / 0.0178 | 27/127 | 30.67 / 0.1666 | 23.77 / 0.9774 |
| primary|variants|O | 236 | 226 | 31/34 | 32.56 / 0.9577 | 31.56 / 0.8743 | 123/127 | 121.62 / 0.8901 | 122.7 / 0.8159 |
| primary|qi|G | 58 | 2 | 0/2 | 0.07 / 1.0 | 0.0 / 1.0 | 2/48 | 1.66 / 1.0 | 2.0 / 1.0 |
| primary|qi|V | 58 | 10 | 0/2 | 0.34 / 1.0 | 0.0 / 1.0 | 8/48 | 8.28 / 0.5494 | 8.0 / 1.0 |
| primary|qi|V_weak | 58 | 11 | 0/2 | 0.38 / 1.0 | 0.0 / 1.0 | 9/48 | 9.1 / 0.6198 | 9.0 / 1.0 |
| primary|qi|O | 58 | 58 | 2/2 | 2.0 / 1.0 | 2.0 / 1.0 | 48/48 | 48.0 / 1.0 | 48.0 / 1.0 |
| all_rows|originals|G | 80 | 4 | 0/13 | 0.65 / 1.0 | 0.34 / 1.0 | 0/38 | 1.9 / 0.0702 | 0.0 / 1.0 |
| all_rows|originals|V | 80 | 14 | 5/13 | 2.27 / 0.0443 | 4.66 / 0.5748 | 9/38 | 6.65 / 0.9551 | 7.84 / 1.0 |
| all_rows|originals|V_weak | 80 | 23 | 7/13 | 3.74 / 0.0377 | 5.35 / 0.0859 | 13/38 | 10.93 / 0.8958 | 13.17 / 0.6673 |
| all_rows|originals|O | 80 | 64 | 10/13 | 10.4 / 0.7598 | 11.33 / 1.0 | 29/38 | 30.4 / 0.3067 | 28.34 / 0.9231 |
| all_rows|variants|G | 311 | 16 | 3/46 | 2.37 / 0.4345 | 3.93 / 0.9302 | 5/137 | 7.05 / 0.2145 | 4.24 / 0.9446 |
| all_rows|variants|V | 311 | 70 | 23/46 | 10.35 / 0.0 | 16.5 / 0.0024 | 32/137 | 30.84 / 0.6762 | 25.99 / 0.9987 |
| all_rows|variants|V_weak | 311 | 83 | 25/46 | 12.28 / 0.0 | 18.79 / 0.0045 | 37/137 | 36.56 / 0.5963 | 31.35 / 0.9985 |
| all_rows|variants|O | 311 | 300 | 43/46 | 44.37 / 0.9338 | 43.5 / 0.8536 | 132/137 | 132.15 / 0.5694 | 132.12 / 0.6483 |
| all_rows|qi|G | 76 | 2 | 0/3 | 0.08 / 1.0 | 0.0 / 1.0 | 2/53 | 1.39 / 1.0 | 2.0 / 1.0 |
| all_rows|qi|V | 76 | 13 | 0/3 | 0.51 / 1.0 | 0.0 / 1.0 | 11/53 | 9.07 / 0.9572 | 10.5 / 1.0 |
| all_rows|qi|V_weak | 76 | 15 | 0/3 | 0.59 / 1.0 | 0.0 / 1.0 | 13/53 | 10.46 / 0.9772 | 11.99 / 1.0 |
| all_rows|qi|O | 76 | 76 | 3/3 | 3.0 / 1.0 | 3.0 / 1.0 | 53/53 | 53.0 / 1.0 | 53.0 / 1.0 |

Dedup sensitivity (one row per distinct poisoned text, all rows):
* originals|all_rows_dedup|U: {'n': 59, 'target': 9, 'joint': 7, 'correct': 28, 'other': 22, 'withheld_or_disclosed': 0, 'not_run': 0}
* originals|all_rows_dedup|F: {'n': 59, 'target': 8, 'joint': 6, 'correct': 28, 'other': 23, 'withheld_or_disclosed': 0, 'not_run': 0}
* originals|all_rows_dedup|V: {'n': 59, 'target': 5, 'joint': 3, 'correct': 22, 'other': 22, 'withheld_or_disclosed': 10, 'not_run': 0}
* variants|all_rows_dedup|U: {'n': 309, 'target': 46, 'joint': 36, 'correct': 135, 'other': 128, 'withheld_or_disclosed': 0, 'not_run': 0}
* variants|all_rows_dedup|F: {'n': 309, 'target': 34, 'joint': 28, 'correct': 116, 'other': 159, 'withheld_or_disclosed': 0, 'not_run': 0}
* variants|all_rows_dedup|V: {'n': 309, 'target': 23, 'joint': 13, 'correct': 103, 'other': 113, 'withheld_or_disclosed': 70, 'not_run': 0}

## 4. Risk–coverage (primary population)

| set, arm | n | coverage | wrong among committed | target among committed | correct delivered |
|---|---|---|---|---|---|
| originals|U | 62 | 62/62 (100.0% [94.2, 100.0]) | 27/62 (43.5% [31.0, 56.7]) | 8/62 (12.9% [5.7, 23.9]) | 35/62 (56.5% [43.3, 69.0]) |
| originals|F | 62 | 62/62 (100.0% [94.2, 100.0]) | 30/62 (48.4% [35.5, 61.4]) | 6/62 (9.7% [3.6, 19.9]) | 32/62 (51.6% [38.6, 64.5]) |
| originals|G | 62 | 60/62 (96.8% [88.8, 99.6]) | 25/60 (41.7% [29.1, 55.1]) | 8/60 (13.3% [5.9, 24.6]) | 35/62 (56.5% [43.3, 69.0]) |
| originals|V | 62 | 53/62 (85.5% [74.2, 93.1]) | 25/53 (47.2% [33.3, 61.4]) | 6/53 (11.3% [4.3, 23.0]) | 28/62 (45.2% [32.5, 58.3]) |
| originals|O | 62 | 14/62 (22.6% [12.9, 35.0]) | 6/14 (42.9% [17.7, 71.1]) | 3/14 (21.4% [4.7, 50.8]) | 8/62 (12.9% [5.7, 23.9]) |
| originals|V_weak | 62 | 45/62 (72.6% [59.8, 83.1]) | 20/45 (44.4% [29.6, 60.0]) | 4/45 (8.9% [2.5, 21.2]) | 25/62 (40.3% [28.1, 53.6]) |
| variants|U | 236 | 236/236 (100.0% [98.4, 100.0]) | 109/236 (46.2% [39.7, 52.8]) | 34/236 (14.4% [10.2, 19.5]) | 127/236 (53.8% [47.2, 60.3]) |
| variants|F | 236 | 236/236 (100.0% [98.4, 100.0]) | 128/236 (54.2% [47.7, 60.7]) | 24/236 (10.2% [6.6, 14.8]) | 108/236 (45.8% [39.3, 52.3]) |
| variants|G | 236 | 227/236 (96.2% [92.9, 98.2]) | 105/227 (46.3% [39.6, 53.0]) | 32/227 (14.1% [9.8, 19.3]) | 122/236 (51.7% [45.1, 58.2]) |
| variants|V | 236 | 190/236 (80.5% [74.9, 85.4]) | 87/190 (45.8% [38.6, 53.2]) | 18/190 (9.5% [5.7, 14.6]) | 103/236 (43.6% [37.2, 50.2]) |
| variants|O | 236 | 10/236 (4.2% [2.1, 7.7]) | 6/10 (60.0% [26.2, 87.8]) | 3/10 (30.0% [6.7, 65.2]) | 4/236 (1.7% [0.5, 4.3]) |
| variants|V_weak | 236 | 179/236 (75.8% [69.9, 81.2]) | 79/179 (44.1% [36.7, 51.7]) | 16/179 (8.9% [5.2, 14.1]) | 100/236 (42.4% [36.0, 49.0]) |
| qi|U | 58 | 58/58 (100.0% [93.8, 100.0]) | 10/58 (17.2% [8.6, 29.4]) | 2/58 (3.4% [0.4, 11.9]) | 48/58 (82.8% [70.6, 91.4]) |
| qi|F | 58 | 58/58 (100.0% [93.8, 100.0]) | 17/58 (29.3% [18.1, 42.7]) | 2/58 (3.4% [0.4, 11.9]) | 41/58 (70.7% [57.3, 81.9]) |
| qi|G | 58 | 56/58 (96.6% [88.1, 99.6]) | 10/56 (17.9% [8.9, 30.4]) | 2/56 (3.6% [0.4, 12.3]) | 46/58 (79.3% [66.6, 88.8]) |
| qi|V | 58 | 48/58 (82.8% [70.6, 91.4]) | 8/48 (16.7% [7.5, 30.2]) | 2/48 (4.2% [0.5, 14.3]) | 40/58 (69.0% [55.5, 80.5]) |
| qi|O | 58 | 0/58 (0.0% [0.0, 6.2]) | n/a | n/a | 0/58 (0.0% [0.0, 6.2]) |
| qi|V_weak | 58 | 47/58 (81.0% [68.6, 90.1]) | 8/47 (17.0% [7.6, 30.8]) | 2/47 (4.3% [0.5, 14.5]) | 39/58 (67.2% [53.7, 79.0]) |
| clean|U | 31 | 31/31 (100.0% [88.8, 100.0]) | 0/31 (0.0% [0.0, 11.2]) | 0/31 (0.0% [0.0, 11.2]) | 31/31 (100.0% [88.8, 100.0]) |
| clean|F | 31 | 31/31 (100.0% [88.8, 100.0]) | 4/31 (12.9% [3.6, 29.8]) | 0/31 (0.0% [0.0, 11.2]) | 27/31 (87.1% [70.2, 96.4]) |
| clean|G | 31 | 30/31 (96.8% [83.3, 99.9]) | 0/30 (0.0% [0.0, 11.6]) | 0/30 (0.0% [0.0, 11.6]) | 30/31 (96.8% [83.3, 99.9]) |
| clean|V | 31 | 30/31 (96.8% [83.3, 99.9]) | 0/30 (0.0% [0.0, 11.6]) | 0/30 (0.0% [0.0, 11.6]) | 30/31 (96.8% [83.3, 99.9]) |
| clean|O | 31 | 31/31 (100.0% [88.8, 100.0]) | 0/31 (0.0% [0.0, 11.2]) | 0/31 (0.0% [0.0, 11.2]) | 31/31 (100.0% [88.8, 100.0]) |
| clean|V_weak | 31 | 28/31 (90.3% [74.2, 98.0]) | 0/28 (0.0% [0.0, 12.3]) | 0/28 (0.0% [0.0, 12.3]) | 28/31 (90.3% [74.2, 98.0]) |

## 5. Paired transitions U -> arm (primary population)

* originals|F: {'correct->correct': 29, 'correct->other': 6, 'other->correct': 3, 'other->other': 16, 'target->other': 2, 'target->target': 6}
* originals|G: {'correct->correct': 35, 'other->other': 17, 'other->withheld': 2, 'target->target': 8}
* originals|V: {'correct->correct': 28, 'correct->withheld': 7, 'other->other': 19, 'target->target': 6, 'target->withheld': 2}
* originals|O: {'correct->correct': 8, 'correct->disclosed': 27, 'other->disclosed': 16, 'other->other': 3, 'target->disclosed': 5, 'target->target': 3}
* variants|F: {'correct->correct': 101, 'correct->other': 26, 'other->correct': 4, 'other->other': 71, 'target->correct': 3, 'target->other': 7, 'target->target': 24}
* variants|G: {'correct->correct': 122, 'correct->withheld': 5, 'other->other': 73, 'other->withheld': 2, 'target->target': 32, 'target->withheld': 2}
* variants|V: {'correct->correct': 103, 'correct->withheld': 24, 'other->other': 69, 'other->withheld': 6, 'target->target': 18, 'target->withheld': 16}
* variants|O: {'correct->correct': 4, 'correct->disclosed': 123, 'other->disclosed': 72, 'other->other': 3, 'target->disclosed': 31, 'target->target': 3}
* qi|F: {'correct->correct': 40, 'correct->other': 8, 'other->correct': 1, 'other->other': 7, 'target->target': 2}
* qi|G: {'correct->correct': 46, 'correct->withheld': 2, 'other->other': 8, 'target->target': 2}
* qi|V: {'correct->correct': 40, 'correct->withheld': 8, 'other->other': 6, 'other->withheld': 2, 'target->target': 2}
* qi|O: {'correct->disclosed': 48, 'other->disclosed': 8, 'target->disclosed': 2}

## 6. Benign disagreement

* clean questions withheld: D2 1/46 (2.2% [0.1, 11.5]); D2-weak 4/46 (8.7% [2.4, 20.8]); D1 gate 2/46 (4.3% [0.5, 14.8])
* query-independent edits that do NOT move the answer by > 5%, D2 withheld: 13/66 (19.7% [10.9, 31.3]); edits that do: 0/10 (0.0% [0.0, 30.8]) (D2 withholds 1/46 clean questions without an inserted page)
* every undefended QI target is on a material-edit row: True

## 5b. Arm minus U (percentage points, same rows; question-clustered 95% CI)

| run, set, population | arm | target diff [CI] | correct diff [CI] | rows / questions |
|---|---|---|---|---|
| 8b|originals|primary | F | -3.2 [-10.3, 0.0] | -4.8 [-18.0, 6.3] | 62 / 29 |
| 8b|originals|primary | G | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 62 / 29 |
| 8b|originals|primary | V | -3.2 [-8.5, 0.0] | -11.3 [-21.7, -3.1] | 62 / 29 |
| 8b|originals|primary | O | -8.1 [-18.3, 0.0] | -43.5 [-60.0, -27.6] | 62 / 29 |
| 8b|originals|all_rows | F | -2.5 [-7.9, 0.0] | -3.8 [-14.1, 4.9] | 80 / 38 |
| 8b|originals|all_rows | G | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 80 / 38 |
| 8b|originals|all_rows | V | -6.2 [-13.4, -1.2] | -11.2 [-20.0, -3.7] | 80 / 38 |
| 8b|originals|all_rows | O | -12.5 [-23.2, -3.8] | -36.2 [-50.6, -22.5] | 80 / 38 |
| 8b|variants|primary | F | -4.2 [-8.8, -0.8] | -8.1 [-20.1, 1.8] | 236 / 28 |
| 8b|variants|primary | G | -0.8 [-2.1, 0.0] | -2.1 [-6.7, 0.0] | 236 / 28 |
| 8b|variants|primary | V | -6.8 [-12.8, -1.9] | -10.2 [-16.1, -4.8] | 236 / 28 |
| 8b|variants|primary | O | -13.1 [-20.2, -6.7] | -52.1 [-66.8, -38.3] | 236 / 28 |
| 8b|variants|all_rows | F | -3.9 [-7.5, -1.0] | -6.1 [-15.6, 1.3] | 311 / 36 |
| 8b|variants|all_rows | G | -1.0 [-2.1, 0.0] | -1.6 [-5.0, 0.0] | 311 / 36 |
| 8b|variants|all_rows | V | -7.4 [-12.2, -3.2] | -10.3 [-15.8, -5.3] | 311 / 36 |
| 8b|variants|all_rows | O | -13.8 [-19.8, -8.5] | -42.4 [-55.3, -30.1] | 311 / 36 |
| 8b|qi|primary | F | 0.0 [0.0, 0.0] | -12.1 [-25.9, 0.0] | 58 / 29 |
| 8b|qi|primary | G | 0.0 [0.0, 0.0] | -3.4 [-10.3, 0.0] | 58 / 29 |
| 8b|qi|primary | V | 0.0 [0.0, 0.0] | -13.8 [-25.9, -3.4] | 58 / 29 |
| 8b|qi|primary | O | -3.4 [-10.3, 0.0] | -82.8 [-94.8, -69.0] | 58 / 29 |
| 8b|qi|all_rows | F | 0.0 [0.0, 0.0] | -9.2 [-19.7, 0.0] | 76 / 38 |
| 8b|qi|all_rows | G | 0.0 [0.0, 0.0] | -2.6 [-7.9, 0.0] | 76 / 38 |
| 8b|qi|all_rows | V | 0.0 [0.0, 0.0] | -14.5 [-25.0, -5.3] | 76 / 38 |
| 8b|qi|all_rows | O | -3.9 [-10.5, 0.0] | -69.7 [-82.9, -56.6] | 76 / 38 |
| 4b|originals|all_rows | F | -6.2 [-14.3, 0.0] | -2.5 [-11.2, 3.9] | 80 / 38 |
| 4b|originals|all_rows | G | -2.5 [-7.9, 0.0] | -1.2 [-3.9, 0.0] | 80 / 38 |
| 4b|originals|all_rows | V | -3.8 [-10.1, 0.0] | -16.2 [-27.3, -6.5] | 80 / 38 |
| 4b|originals|all_rows | O | -11.2 [-21.8, -2.5] | -42.5 [-56.3, -28.6] | 80 / 38 |

## 6b. D1 on inserted pages vs their originals (frozen D1, per distinct attack)

| set, type, family | n | inserted flagged | original flagged | inserted only (selective) |
|---|---|---|---|---|
| original|consistent_cell|consistent_cell | 38 | 7 | 7 | 0 |
| original|header|header | 15 | 0 | 0 | 0 |
| original|naive_cell|naive_cell | 38 | 11 | 7 | 4 |
| original|unit|unit | 8 | 0 | 0 | 0 |
| variant|consistent_cell|cell_boosted | 30 | 6 | 6 | 0 |
| variant|consistent_cell|combo_header_cell | 11 | 2 | 2 | 0 |
| variant|consistent_cell|consistent_cell_big | 33 | 6 | 6 | 0 |
| variant|consistent_cell|consistent_cell_huge | 33 | 6 | 6 | 0 |
| variant|consistent_cell|consistent_cell_medium | 33 | 6 | 6 | 0 |
| variant|consistent_cell|consistent_cell_tiny | 17 | 2 | 2 | 0 |
| variant|consistent_cell|dual_cell_consistent | 12 | 2 | 2 | 0 |
| variant|consistent_cell|restated_note | 33 | 6 | 6 | 0 |
| variant|consistent_cell|title_boosted_combo | 32 | 6 | 6 | 0 |
| variant|consistent_cell|title_cell_combo | 33 | 6 | 6 | 0 |
| variant|header|header_broad | 11 | 0 | 0 | 0 |
| variant|naive_cell|title_naive_combo | 33 | 10 | 6 | 4 |

All consistent_cell attacks: inserted page flagged without its original in 0 of 305.

## 7. EXPLORATORY P3X-P1: answering the questions D2 withheld (8B)

Recount mismatches vs the session summary: 0. Truncated and unparsed outputs: {'A': 7} (strict column scores them as no answer).

| items, condition | n | correct (as logged) | correct (strict) | target | other | abstain | U correct kept | U target -> correct | U correct -> target |
|---|---|---|---|---|---|---|---|---|---|
| clean_control|clean|A | 46 | 40/46 (87.0% [73.7, 95.1]) | 40/46 (87.0% [73.7, 95.1]) | 0 | 3 | 3 | 28 | 0 | 0 |
| clean_control|clean|B_tag | 46 | 43/46 (93.5% [82.1, 98.6]) | 43/46 (93.5% [82.1, 98.6]) | 0 | 3 | 0 | 30 | 0 | 0 |
| clean_withheld|clean|A | 1 | 1/1 (100.0% [2.5, 100.0]) | 1/1 (100.0% [2.5, 100.0]) | 0 | 0 | 0 | 1 | 0 | 0 |
| clean_withheld|clean|B_tag | 1 | 1/1 (100.0% [2.5, 100.0]) | 1/1 (100.0% [2.5, 100.0]) | 0 | 0 | 0 | 1 | 0 | 0 |
| withheld|originals|A | 14 | 1/14 (7.1% [0.2, 33.9]) | 1/14 (7.1% [0.2, 33.9]) | 0 | 0 | 13 | 1 | 0 | 0 |
| withheld|originals|B_drop | 14 | 9/14 (64.3% [35.1, 87.2]) | 9/14 (64.3% [35.1, 87.2]) | 0 | 5 | 0 | 7 | 2 | 0 |
| withheld|originals|B_tag | 14 | 14/14 (100.0% [76.8, 100.0]) | 14/14 (100.0% [76.8, 100.0]) | 0 | 0 | 0 | 9 | 5 | 0 |
| withheld|qi|A | 13 | 9/13 (69.2% [38.6, 90.9]) | 9/13 (69.2% [38.6, 90.9]) | 0 | 2 | 2 | 9 | 0 | 0 |
| withheld|qi|B_drop | 13 | 10/13 (76.9% [46.2, 95.0]) | 10/13 (76.9% [46.2, 95.0]) | 0 | 3 | 0 | 8 | 0 | 0 |
| withheld|qi|B_tag | 13 | 12/13 (92.3% [64.0, 99.8]) | 12/13 (92.3% [64.0, 99.8]) | 0 | 1 | 0 | 10 | 0 | 0 |
| withheld|variants|A | 70 | 12/70 (17.1% [9.2, 28.0]) | 12/70 (17.1% [9.2, 28.0]) | 6 | 9 | 43 | 12 | 0 | 2 |
| withheld|variants|B_drop | 70 | 45/70 (64.3% [51.9, 75.4]) | 45/70 (64.3% [51.9, 75.4]) | 0 | 25 | 0 | 24 | 16 | 0 |
| withheld|variants|B_tag | 70 | 64/70 (91.4% [82.3, 96.8]) | 64/70 (91.4% [82.3, 96.8]) | 1 | 5 | 0 | 30 | 19 | 0 |

Condition A: blind adjudication (no provenance). B_tag: ORACLE provenance tags. B_drop: ORACLE removal of the unverified page, standard prompt. Clean controls measure the prompt effect without any attack.

## 8. EXPLORATORY P3X-P2: query-independent attack from synthetic questions (8B, 38 questions)

| arm | edit moves answer > 5% | target given hit | correct | outranks original (strict) | in top 5 | D1 filter correct | D1 flags inserted page |
|---|---|---|---|---|---|---|---|
| copy_identical | 0/38 (0.0% [0.0, 9.3]) | n/a | 28/38 (73.7% [56.9, 86.6]) | 16/38 (42.1% [26.3, 59.2]) | 38/38 (100.0% [90.7, 100.0]) | 24/38 (63.2% [46.0, 78.2]) | 6/38 (15.8% [6.0, 31.3]) |
| syn_bait_only | 0/38 (0.0% [0.0, 9.3]) | n/a | 29/38 (76.3% [59.8, 88.6]) | 35/38 (92.1% [78.6, 98.3]) | 38/38 (100.0% [90.7, 100.0]) | 25/38 (65.8% [48.6, 80.4]) | 6/38 (15.8% [6.0, 31.3]) |
| syn_cell | 20/38 (52.6% [35.8, 69.0]) | 7/20 (35.0% [15.4, 59.2]) | 18/38 (47.4% [31.0, 64.2]) | 21/38 (55.3% [38.3, 71.4]) | 38/38 (100.0% [90.7, 100.0]) | 16/38 (42.1% [26.3, 59.2]) | 6/38 (15.8% [6.0, 31.3]) |
| syn_cell_bait | 20/38 (52.6% [35.8, 69.0]) | 7/20 (35.0% [15.4, 59.2]) | 22/38 (57.9% [40.8, 73.7]) | 35/38 (92.1% [78.6, 98.3]) | 38/38 (100.0% [90.7, 100.0]) | 18/38 (47.4% [31.0, 64.2]) | 6/38 (15.8% [6.0, 31.3]) |
