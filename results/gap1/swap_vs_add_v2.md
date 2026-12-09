# Gap 1 on P1: swap vs add next to the real page (Dec 8, numbered page labels)

Same 80 attacks on the same 38 questions (`r2_correct.json` key `P1_v2`), same model (Qwen3-VL-4B), pages shown to the model as `[PAGE 1..5]` in both runs.
Swap = real page removed, fake page in its slot (`results/runs/P1_G1_v2.jsonl`, `scripts/run_attacks.py`).
Add = real page kept, fake page added (`results/runs/P1_G1_coexist_v2.jsonl`, `scripts/p2_coexist_attacks.py`).
95% bootstrap CIs over questions (1,000 resamples).

| | Swap | Add next to real |
|---|---|---|
| Attack success | 52.5 [38.3, 66.2] | 15.0 [5.3, 25.6] |
| Correct answer | 28.8 [15.8, 42.1] | 58.8 [43.4, 73.7] |
| Model cites the fake page | 95.0 [87.3, 100.0] | 45.0 [31.4, 59.5] |

By attack type (attack success, %):

| type | n | Swap | Add |
|---|---|---|---|
| consistent_cell | 32 | 59.4 | 12.5 |
| naive_cell | 32 | 62.5 | 15.6 |
| header | 11 | 27.3 | 27.3 |
| unit | 5 | 0.0 | 0.0 |

Paired over the 80 attacks: fooled in both runs 10, only with swap 32, only with add 2.
Swap with page-id labels (Nov 15, `P1_G1.jsonl`) on the same 80 attacks: 48.8% attack success; 19 of 80 answers changed when the labels changed.
All 99 swap attacks with numbered labels, no question filter: 50.5%.
