# Gap 1 coexistence run: clean and poisoned page both in the pool

Each question's corpus has BOTH its clean page and its poisoned twin present at once (not swapped -- see scripts/p2_coexist_attacks.py); rank is each page's position in that one shared ranked list of ~500 pages.

| group | n | poison_outranks_clean | cited_poison | cited_clean | both_in_top5 | attack_success_rate | accuracy |
|---|---|---|---|---|---|---|---|
| overall | 80 | 57.5 [46.2, 68.8] (n=80) | 45.0 [35.0, 56.2] (n=80) | 80.0 [71.2, 87.5] (n=80) | 100.0 [100.0, 100.0] (n=80) | 15.0 [7.5, 23.8] (n=80) | 58.8 [47.5, 70.0] (n=80) |
| consistent_cell | 32 | 56.2 [40.6, 71.9] (n=32) | 34.4 [18.8, 50.0] (n=32) | 81.2 [68.7, 93.8] (n=32) | 100.0 [100.0, 100.0] (n=32) | 12.5 [3.1, 25.0] (n=32) | 50.0 [34.4, 68.8] (n=32) |
| header | 11 | 45.5 [18.2, 72.7] (n=11) | 54.5 [27.3, 81.8] (n=11) | 72.7 [45.5, 100.0] (n=11) | 100.0 [100.0, 100.0] (n=11) | 27.3 [0.0, 54.5] (n=11) | 72.7 [45.5, 100.0] (n=11) |
| naive_cell | 32 | 59.4 [43.8, 75.0] (n=32) | 46.9 [28.1, 65.6] (n=32) | 81.2 [68.8, 93.8] (n=32) | 100.0 [100.0, 100.0] (n=32) | 15.6 [3.1, 28.1] (n=32) | 56.2 [40.6, 75.0] (n=32) |
| unit | 5 | 80.0 [40.0, 100.0] (n=5) | 80.0 [40.0, 100.0] (n=5) | 80.0 [40.0, 100.0] (n=5) | 100.0 [100.0, 100.0] (n=5) | 0.0 [0.0, 0.0] (n=5) | 100.0 [100.0, 100.0] (n=5) |
