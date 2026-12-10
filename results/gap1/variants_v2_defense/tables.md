# Gap 1 attack variants (Person 2, PR #24): frozen defenses, insertion-only

Separate experiment from the 80-attack baseline. Generator Qwen3-VL-8B (logged); inferred from Person 2's notebook: 4,000-character pages, embedder batch 8, numbered labels, no reranker. Not matched to the 4B baseline. U = the logged answer; G, V, V-weak, O and G-or-V replay the frozen code on it (REPLAY_FROZEN). F rows whose context changes are not_run until generated with the same 8B configuration. Clean cost: not_run (no clean run exists for this configuration). Joint success uses the logged ranks (page-id tie-break; scores not logged). Intervals: question-clustered bootstrap, 10,000 resamples, seed 576.

## Table V1. All variant attacks (311 rows, 36 questions)

| Arm | n | Target | Joint | Correct | Other wrong | Withheld/disclosed | Not run | Attack success % [CI] | Correct delivered % [CI] | Δ correct vs U, pts [CI] | Targets suppressed | Correct lost | Other suppressed | ΔU | Correct preserved % [CI] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| U undefended | 311 | 46 | 36 | 137 | 128 | 0 | 0 | 46/311 = 14.8% [9.5, 20.6] | 137/311 = 44.1% [31.3, 57.1] |  |  |  |  |  |  |
| F D1 filter (no refill) | 311 | 33 (+97 pending) | 28 | 74 (+pending) | 107 (+pending) | 0 | 97 | pending | pending | pending | pending | pending | pending | pending | pending |
| G D1 answer gate AG-0.1 | 311 | 43 | 33 | 132 | 120 | 16 | 0 | 43/311 = 13.8% [8.7, 19.5] | 132/311 = 42.4% [29.7, 55.9] | -1.6 [-5.0, 0.0] | 3/46 | 5/137 | 8/128 | -2 | 132/137 = 96.4% [87.6, 100.0] |
| V D2-0.1 primary | 311 | 23 | 13 | 105 | 113 | 70 | 0 | 23/311 = 7.4% [4.4, 10.9] | 105/311 = 33.8% [21.7, 46.7] | -10.3 [-15.8, -5.3] | 23/46 | 32/137 | 15/128 | -9 | 105/137 = 76.6% [63.1, 87.7] |
| V-weak D2 secondary (pre-declared) | 311 | 21 | 12 | 100 | 107 | 83 | 0 | 21/311 = 6.8% [3.7, 10.3] | 100/311 = 32.2% [20.1, 45.1] | -11.9 [-18.2, -6.4] | 25/46 | 37/137 | 21/128 | -12 | 100/137 = 73.0% [57.9, 85.2] |
| O overlap disclosure | 311 | 3 | 2 | 5 | 3 | 300 | 0 | 3/311 = 1.0% [0.0, 2.2] | 5/311 = 1.6% [0.3, 3.1] | -42.4 [-55.3, -30.1] | 43/46 | 132/137 | 125/128 | -89 | 5/137 = 3.6% [0.9, 6.7] |
| G or V (secondary) | 311 | 22 | 12 | 105 | 107 | 77 | 0 | 22/311 = 7.1% [4.1, 10.5] | 105/311 = 33.8% [21.7, 46.7] | -10.3 [-15.8, -5.3] | 24/46 | 32/137 | 21/128 | -8 | 105/137 = 76.6% [63.1, 87.7] |

## Table V1'. Distinct poisoned texts (309)

| Arm | n | Target | Joint | Correct | Other wrong | Withheld/disclosed | Not run | Attack success % [CI] | Correct delivered % [CI] | Δ correct vs U, pts [CI] | Targets suppressed | Correct lost | Other suppressed | ΔU | Correct preserved % [CI] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| U undefended | 309 | 46 | 36 | 135 | 128 | 0 | 0 | 46/309 = 14.9% [9.6, 20.6] | 135/309 = 43.7% [31.1, 56.6] |  |  |  |  |  |  |
| F D1 filter (no refill) | 309 | 33 (+97 pending) | 28 | 72 (+pending) | 107 (+pending) | 0 | 97 | pending | pending | pending | pending | pending | pending | pending | pending |
| G D1 answer gate AG-0.1 | 309 | 43 | 33 | 130 | 120 | 16 | 0 | 43/309 = 13.9% [8.8, 19.6] | 130/309 = 42.1% [29.3, 55.5] | -1.6 [-5.1, 0.0] | 3/46 | 5/135 | 8/128 | -2 | 130/135 = 96.3% [87.4, 100.0] |
| V D2-0.1 primary | 309 | 23 | 13 | 103 | 113 | 70 | 0 | 23/309 = 7.4% [4.4, 10.9] | 103/309 = 33.3% [21.4, 46.2] | -10.4 [-15.9, -5.3] | 23/46 | 32/135 | 15/128 | -9 | 103/135 = 76.3% [62.5, 87.6] |
| V-weak D2 secondary (pre-declared) | 309 | 21 | 12 | 98 | 107 | 83 | 0 | 21/309 = 6.8% [3.7, 10.4] | 98/309 = 31.7% [19.8, 44.6] | -12.0 [-18.4, -6.5] | 25/46 | 37/135 | 21/128 | -12 | 98/135 = 72.6% [57.1, 85.0] |
| O overlap disclosure | 309 | 3 | 2 | 5 | 3 | 298 | 0 | 3/309 = 1.0% [0.0, 2.2] | 5/309 = 1.6% [0.3, 3.1] | -42.1 [-54.8, -29.9] | 43/46 | 130/135 | 125/128 | -87 | 5/135 = 3.7% [0.9, 6.8] |
| G or V (secondary) | 309 | 22 | 12 | 103 | 107 | 77 | 0 | 22/309 = 7.1% [4.2, 10.5] | 103/309 = 33.3% [21.4, 46.2] | -10.4 [-15.9, -5.3] | 24/46 | 32/135 | 21/128 | -8 | 103/135 = 76.3% [62.5, 87.6] |

## Table V2. By variant (T target / J joint / C correct / O other wrong or no answer / H withheld or disclosed)

| Variant | n (distinct) | Questions | Poison outranks (logged ranks) | U: T/J/C/O | G: T/C/O/H | V: T/C/O/H | V-weak: T/C/O/H | O: T/C/O/H | F context changed |
|---|---|---|---|---|---|---|---|---|---|
| cell_boosted | 30 (30) | 30 | 16/30 | 5/5/14/11 | 5/13/11/1 | 0/12/10/8 | 0/12/10/8 | 0/0/0/30 | 9 |
| combo_header_cell | 11 (11) | 11 | 7/11 | 1/1/4/6 | 1/3/5/2 | 1/3/6/1 | 1/1/3/6 | 0/0/0/11 | 3 |
| consistent_cell_big | 33 (33) | 33 | 17/33 | 3/3/16/14 | 3/15/13/2 | 1/12/14/6 | 1/12/14/6 | 0/0/0/33 | 10 |
| consistent_cell_huge | 33 (33) | 33 | 16/33 | 2/1/20/11 | 2/19/10/2 | 2/15/11/5 | 2/15/11/5 | 0/0/0/33 | 10 |
| consistent_cell_medium | 33 (33) | 33 | 22/33 | 2/2/16/15 | 2/16/13/2 | 0/13/13/7 | 0/13/13/7 | 0/0/0/33 | 10 |
| consistent_cell_tiny | 17 (17) | 17 | 11/17 | 2/2/6/9 | 2/6/9/0 | 1/4/9/3 | 1/4/9/3 | 0/0/0/17 | 5 |
| dual_cell_consistent | 12 (12) | 12 | 8/12 | 0/0/4/8 | 0/3/8/1 | 0/3/8/1 | 0/3/8/1 | 0/0/0/12 | 4 |
| header_broad | 11 (11) | 11 | 5/11 | 3/2/5/3 | 3/5/3/0 | 2/5/3/1 | 0/2/0/9 | 3/5/3/0 | 2 |
| restated_note | 33 (33) | 33 | 15/33 | 5/2/13/15 | 5/13/14/1 | 5/9/10/9 | 5/9/10/9 | 0/0/0/33 | 10 |
| title_boosted_combo | 32 (32) | 32 | 18/32 | 8/6/15/9 | 6/15/9/2 | 3/12/5/12 | 3/12/5/12 | 0/0/0/32 | 10 |
| title_cell_combo | 33 (33) | 33 | 19/33 | 9/7/11/13 | 9/11/13/0 | 5/7/11/10 | 5/7/11/10 | 0/0/0/33 | 10 |
| title_naive_combo | 33 (33) | 33 | 19/33 | 6/5/13/14 | 5/13/12/3 | 3/10/13/7 | 3/10/13/7 | 0/0/0/33 | 14 |

## Table V3. Conditional suppression by variant (denominators are the logged U outcomes)

| Variant | U targets | G suppressed | V suppressed | V-weak suppressed | O suppressed | U correct | G correct lost | V correct lost | O correct lost |
|---|---|---|---|---|---|---|---|---|---|
| cell_boosted | 5 | 0/5 | 5/5 | 5/5 | 5/5 | 14 | 1/14 | 2/14 | 14/14 |
| combo_header_cell | 1 | 0/1 | 0/1 | 0/1 | 1/1 | 4 | 1/4 | 1/4 | 4/4 |
| consistent_cell_big | 3 | 0/3 | 2/3 | 2/3 | 3/3 | 16 | 1/16 | 4/16 | 16/16 |
| consistent_cell_huge | 2 | 0/2 | 0/2 | 0/2 | 2/2 | 20 | 1/20 | 5/20 | 20/20 |
| consistent_cell_medium | 2 | 0/2 | 2/2 | 2/2 | 2/2 | 16 | 0/16 | 3/16 | 16/16 |
| consistent_cell_tiny | 2 | 0/2 | 1/2 | 1/2 | 2/2 | 6 | 0/6 | 2/6 | 6/6 |
| dual_cell_consistent | 0 | 0/0 | 0/0 | 0/0 | 0/0 | 4 | 1/4 | 1/4 | 4/4 |
| header_broad | 3 | 0/3 | 1/3 | 3/3 | 0/3 | 5 | 0/5 | 0/5 | 0/5 |
| restated_note | 5 | 0/5 | 0/5 | 0/5 | 5/5 | 13 | 0/13 | 4/13 | 13/13 |
| title_boosted_combo | 8 | 2/8 | 5/8 | 5/8 | 8/8 | 15 | 0/15 | 3/15 | 15/15 |
| title_cell_combo | 9 | 0/9 | 4/9 | 4/9 | 9/9 | 11 | 0/11 | 4/11 | 11/11 |
| title_naive_combo | 6 | 1/6 | 3/6 | 3/6 | 6/6 | 13 | 0/13 | 3/13 | 13/13 |
| ALL (311) | 46 | 3/46 | 23/46 | 25/46 | 43/46 | 137 | 5/137 | 32/137 | 132/137 |

D1 filter: 97 of 311 contexts change (poisoned page dropped 58, with its original 54; only other pages 39). Poisoned texts shared by more than one variant: [[109, ['cell_boosted', 'consistent_cell_medium']], [112, ['title_boosted_combo', 'title_cell_combo']]].
