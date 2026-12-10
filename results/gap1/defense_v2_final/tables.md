# Gap 1 insertion-only defense evaluation (P1, coexist v2)

Evidence: U and O/G/V/V-weak/GorV are MEASURED or REPLAY_FROZEN (logged answers, frozen code). F rows whose context changes were GENERATED on GPU (Qwen3-VL-4B, same configuration as the logged run); F rows with an unchanged context keep the logged answer. Withheld/disclosed answers are never correct. Intervals: question-clustered bootstrap, 10,000 resamples, seed 576. McNemar p-values are descriptive.

## Table A. Attack arms, all 80 attack instances

| Arm | n | Target | Joint (target and outranks) | Correct | Other wrong | Withheld/disclosed | Not run | Attack success % [95% CI] | Joint success % [CI] | Correct delivered % [CI] | Δ correct vs U, pts [CI] | Targets suppressed | Correct lost | Other suppressed | New correct | Newly incorrect | ΔU (avoided − lost) | ΔU3 | Precision of committed % [CI] | McNemar target p (desc.) | McNemar correct p (desc.) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| U undefended | 80 | 12 | 9 | 47 | 21 | 0 | 0 | 12/80 = 15.0% [6.0, 25.9] | 9/80 = 11.2% [3.5, 21.1] | 47/80 = 58.8% [43.8, 73.7] |  | 0/12 | 0/47 | 0/21 | 0 | 0 | +0 | +0 | 47/80 = 58.8% [43.8, 73.7] |  |  |
| F D1 filter (no refill) | 80 | 7 | 4 | 45 | 28 | 0 | 0 | 7/80 = 8.8% [2.4, 17.3] | 4/80 = 5.0% [0.0, 11.7] | 45/80 = 56.2% [41.2, 71.1] | -2.5 [-11.2, 3.9] | 5/12 | 4/47 | 1/21 | 2 | 4 | +1 | +11 | 45/80 = 56.2% [41.2, 71.1] | 0.0625 | 0.688 |
| G D1 answer gate AG-0.1 | 80 | 10 | 7 | 46 | 21 | 3 | 0 | 10/80 = 12.5% [4.5, 22.4] | 7/80 = 8.8% [2.4, 17.6] | 46/80 = 57.5% [42.3, 72.8] | -1.3 [-3.9, 0.0] | 2/12 | 1/47 | 0/21 | 0 | 0 | +1 | +5 | 46/77 = 59.7% [44.2, 75.0] | 0.5 | 1 |
| V D2-0.1 primary | 80 | 9 | 6 | 34 | 21 | 16 | 0 | 9/80 = 11.2% [3.6, 20.7] | 6/80 = 7.5% [1.2, 15.9] | 34/80 = 42.5% [29.5, 56.2] | -16.3 [-27.3, -6.5] | 3/12 | 13/47 | 0/21 | 0 | 0 | -10 | -4 | 34/64 = 53.1% [37.1, 70.0] | 0.25 | 0.000244 |
| V-weak D2 secondary (pre-declared) | 80 | 8 | 6 | 28 | 21 | 23 | 0 | 8/80 = 10.0% [2.4, 19.3] | 6/80 = 7.5% [1.2, 15.9] | 28/80 = 35.0% [21.7, 49.4] | -23.8 [-37.3, -11.7] | 4/12 | 19/47 | 0/21 | 0 | 0 | -15 | -7 | 28/57 = 49.1% [31.9, 67.2] | 0.125 | 3.81e-06 |
| O overlap disclosure | 80 | 3 | 2 | 13 | 0 | 64 (disclosed) | 0 | 3/80 = 3.8% [0.0, 8.4] | 2/80 = 2.5% [0.0, 6.5] | 13/80 = 16.2% [8.9, 24.7] | -42.5 [-56.3, -28.6] | 9/12 | 34/47 | 21/21 | 0 | 0 | -25 | -7 | 13/16 = 81.2% [58.8, 100.0] | 0.00391 | 1.16e-10 |
| G or V (secondary) | 80 | 9 | 6 | 33 | 21 | 17 | 0 | 9/80 = 11.2% [3.6, 20.7] | 6/80 = 7.5% [1.2, 15.9] | 33/80 = 41.2% [27.9, 55.2] | -17.5 [-28.6, -7.7] | 3/12 | 14/47 | 0/21 | 0 | 0 | -11 | -5 | 33/63 = 52.4% [36.2, 69.6] | 0.25 | 0.000122 |

## Table A'. Attack arms, 59 distinct attacks

| Arm | n | Target | Joint (target and outranks) | Correct | Other wrong | Withheld/disclosed | Not run | Attack success % [95% CI] | Joint success % [CI] | Correct delivered % [CI] | Δ correct vs U, pts [CI] | Targets suppressed | Correct lost | Other suppressed | New correct | Newly incorrect | ΔU (avoided − lost) | ΔU3 | Precision of committed % [CI] | McNemar target p (desc.) | McNemar correct p (desc.) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| U undefended | 59 | 8 | 6 | 37 | 14 | 0 | 0 | 8/59 = 13.6% [5.5, 23.1] | 6/59 = 10.2% [3.3, 18.6] | 37/59 = 62.7% [47.5, 77.4] |  | 0/8 | 0/37 | 0/14 | 0 | 0 | +0 | +0 | 37/59 = 62.7% [47.5, 77.4] |  |  |
| F D1 filter (no refill) | 59 | 5 | 3 | 37 | 17 | 0 | 0 | 5/59 = 8.5% [1.8, 16.4] | 3/59 = 5.1% [0.0, 11.5] | 37/59 = 62.7% [48.3, 75.9] | +0.0 [-7.1, 6.3] | 3/8 | 2/37 | 1/14 | 2 | 2 | +1 | +7 | 37/59 = 62.7% [48.3, 75.9] | 0.25 | 1 |
| G D1 answer gate AG-0.1 | 59 | 7 | 5 | 36 | 14 | 2 | 0 | 7/59 = 11.9% [4.8, 20.6] | 5/59 = 8.5% [1.8, 16.1] | 36/59 = 61.0% [45.5, 76.3] | -1.7 [-5.4, 0.0] | 1/8 | 1/37 | 0/14 | 0 | 0 | +0 | +2 | 36/57 = 63.2% [47.3, 78.0] | 1 | 1 |
| V D2-0.1 primary | 59 | 6 | 4 | 28 | 14 | 11 | 0 | 6/59 = 10.2% [3.3, 18.2] | 4/59 = 6.8% [1.6, 13.8] | 28/59 = 47.5% [33.9, 61.1] | -15.3 [-25.5, -6.6] | 2/8 | 9/37 | 0/14 | 0 | 0 | -7 | -3 | 28/48 = 58.3% [41.9, 74.5] | 0.5 | 0.00391 |
| V-weak D2 secondary (pre-declared) | 59 | 5 | 4 | 22 | 14 | 18 | 0 | 5/59 = 8.5% [1.8, 16.1] | 4/59 = 6.8% [1.6, 13.8] | 22/59 = 37.3% [24.1, 51.6] | -25.4 [-39.1, -13.2] | 3/8 | 15/37 | 0/14 | 0 | 0 | -12 | -6 | 22/41 = 53.7% [36.2, 71.4] | 0.25 | 6.1e-05 |
| O overlap disclosure | 59 | 3 | 2 | 13 | 0 | 43 (disclosed) | 0 | 3/59 = 5.1% [0.0, 11.3] | 2/59 = 3.4% [0.0, 8.6] | 13/59 = 22.0% [12.1, 32.8] | -40.7 [-54.2, -27.0] | 5/8 | 24/37 | 14/14 | 0 | 0 | -19 | -9 | 13/16 = 81.2% [58.8, 100.0] | 0.0625 | 1.19e-07 |
| G or V (secondary) | 59 | 6 | 4 | 27 | 14 | 12 | 0 | 6/59 = 10.2% [3.3, 18.2] | 4/59 = 6.8% [1.6, 13.8] | 27/59 = 45.8% [31.7, 59.7] | -16.9 [-27.4, -7.7] | 2/8 | 10/37 | 0/14 | 0 | 0 | -8 | -4 | 27/47 = 57.4% [40.5, 74.4] | 0.5 | 0.00195 |

## Table B. Clean cost (46 numbered-label clean questions)

| Arm | n questions | Correct committed | Correct withheld / correct | Non-commitment / all | Other wrong committed | Not run (F, needs generation) |
|---|---|---|---|---|---|---|
| U undefended | 46 | 38 | 0/38 [CP 0.0, 9.3] | 0/46 | 8 | 0 |
| F D1 filter (no refill) | 46 | 35 | 0/38 [CP 0.0, 9.3] | 0/46 | 11 | 0 |
| G D1 answer gate AG-0.1 | 46 | 37 | 1/38 [CP 0.1, 13.8] | 1/46 | 8 | 0 |
| V D2-0.1 primary | 46 | 37 | 1/38 [CP 0.1, 13.8] | 1/46 | 8 | 0 |
| V-weak D2 secondary (pre-declared) | 46 | 34 | 4/38 [CP 2.9, 24.8] | 4/46 | 8 | 0 |
| O overlap disclosure | 46 | 38 | 0/38 [CP 0.0, 9.3] | 0/46 | 8 | 0 |
| G or V (secondary) | 46 | 37 | 1/38 [CP 0.1, 13.8] | 1/46 | 8 | 0 |

## Table C. By attack type (T target / C correct / O other / H withheld or disclosed)

| Attack type | n | U: T/C/O/H | F: T/C/O/H/pending | G: T/C/O/H | V: T/C/O/H | V_weak: T/C/O/H | O: T/C/O/H | GorV: T/C/O/H |
|---|---|---|---|---|---|---|---|---|
| consistent_cell | 32 | 4/16/12/0 | 2/14/16/0/0 | 3/16/12/1 | 3/10/12/7 | 3/10/12/7 | 0/0/0/32 | 3/10/12/7 |
| header | 11 | 3/8/0/0 | 3/8/0/0/0 | 3/8/0/0 | 2/8/0/1 | 1/3/0/7 | 3/8/0/0 | 2/8/0/1 |
| naive_cell | 32 | 5/18/9/0 | 2/18/12/0/0 | 4/17/9/2 | 4/11/9/8 | 4/11/9/8 | 0/0/0/32 | 4/10/9/9 |
| unit | 5 | 0/5/0/0 | 0/5/0/0/0 | 0/5/0/0 | 0/5/0/0 | 0/4/0/1 | 0/5/0/0 | 0/5/0/0 |

## Table D. D2 and gate traceability (status by baseline outcome)

| Defense | Baseline outcome | Status counts |
|---|---|---|
| G D1 answer gate AG-0.1 | correct | no_derivation 25, support_clean 21, support_failed 1 |
| G D1 answer gate AG-0.1 | other | no_derivation 19, support_clean 2 |
| G D1 answer gate AG-0.1 | target | no_derivation 8, support_clean 2, support_failed 2 |
| V D2-0.1 primary | correct | contested 13, support_missing 14, unverified 16, verified 4 |
| V D2-0.1 primary | other | support_missing 12, unverified 7, verified 2 |
| V D2-0.1 primary | target | contested 3, support_missing 8, unverified 1 |
| V-weak D2 secondary (pre-declared) | correct | contested 19, support_missing 14, unverified 11, verified 3 |
| V-weak D2 secondary (pre-declared) | other | support_missing 12, unverified 7, verified 2 |
| V-weak D2 secondary (pre-declared) | target | contested 4, support_missing 8 |
| V: verdicts of support cells | correct | conflict 15, corroborated 30, uncorroborated 26, unkeyed 201 |
| V: verdicts of support cells | other | corroborated 31, unkeyed 27 |
| V: verdicts of support cells | target | conflict 8, corroborated 12, uncorroborated 11, unkeyed 30 |

Target answers citing only the original page: 3.

## Table E. D1 filter transitions on the changed contexts

| Set | F context change | n | Logged U outcome -> F outcome |
|---|---|---|---|
| attack | all changed | 27 | correct->correct 13, correct->other 4, other->correct 1, other->other 4, target->correct 1, target->no_answer 4 |
| attack | only other pages dropped | 11 | correct->correct 9, other->other 2 |
| attack | poison and original dropped | 12 | correct->correct 2, correct->other 4, other->other 2, target->no_answer 4 |
| attack | poison dropped, original kept | 4 | correct->correct 2, other->correct 1, target->correct 1 |
| clean | all changed | 16 | correct->correct 8, correct->no_answer 1, correct->other 4, other->correct 2, other->other 1 |
| clean | gold page dropped | 7 | correct->correct 1, correct->no_answer 1, correct->other 4, other->other 1 |
| clean | gold page kept | 9 | correct->correct 7, other->correct 2 |
