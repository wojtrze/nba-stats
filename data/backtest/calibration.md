# Calibration of the props model

The model's chance for a side is mapped to sigmoid(a·logit(market) + b·(logit(model) − logit(market)) + c·[Over] + d): a = weight of the bookmaker's margin-free chance, b = weight of the model's opinion beyond it, c = Over/Under bias, d = offset. Identity: a = b = 1, c = d = 0. Lines: Unibet 2022/23 29331, Superbet 2026/27 55315.

How to read b: it's how much of the model's disagreement with the price held up on past lines (b = 0.1 keeps a tenth of it). It calibrates the model's point chance only; it says nothing about whether the model's 95% range (edge low) is right, and a well-calibrated chance close to the price is not a betting edge.

## Held-out check

Coefficients fitted on the earlier lines of every source: a = 1.198, b = 0.152, c = 0.000, d = 0.000

### Unibet 2022/23: fitted on Nov 09 2022 – Jan 31 2023 (15568 lines), scored on Feb 01 2023 – May 08 2023 (13763 lines)

How well the chances predict the results (lower is better):

| chances | log loss | Brier |
|---|---|---|
| Market (margin-free price) | 0.6895 | 0.2482 |
| Uncalibrated model | 0.7025 | 0.2540 |
| Calibrated model | 0.6893 | 0.2481 |

Betting the unseen lines (1 unit each, at the line's odds):

| strategy | bets | hit % | ci low % | ci high % | ROI % | avg odds |
|---|---|---|---|---|---|---|
| Always Under | 13763 | 53.4 | 52.6 | 54.2 | -0.6 | 1.9 |
| Always Over | 13763 | 46.6 | 45.8 | 47.4 | -11.4 | 1.9 |
| Calibrated pick, every line | 13763 | 52.7 | 51.8 | 53.5 | -4.0 | 1.8 |
| Calibrated pick, edge > 0 | 729 | 55.0 | 51.4 | 58.6 | -1.2 | 1.8 |

Signal efficiency: every line whose calibrated edge reaches the threshold (cumulative):

| edge ≥ pp | expected % | bets | hit % | ci low % | ci high % | ROI % | avg odds | break-even % | nights |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 56.5 | 729 | 55.0 | 51.4 | 58.6 | -1.2 | 1.8 | 55.6 | 71 |
| 1 | 56.9 | 227 | 55.9 | 49.4 | 62.3 | 1.6 | 1.8 | 55.1 | 51 |
| 2 | 57.5 | 77 | 50.6 | 39.7 | 61.5 | -8.5 | 1.8 | 54.7 | 27 |
| 3 | 57.8 | 21 | 47.6 | 28.3 | 67.6 | -14.8 | 1.9 | 54.2 | 8 |
| 4 | 60.2 | 4 | 50.0 | 15.0 | 85.0 | -8.7 | 1.8 | 55.9 | 3 |
| 5 | – | 0 | – | – | – | – | – | – | 0 |

Calibration on the unseen lines (both sides of every line):

| chance | rows | predicted % | won % |
|---|---|---|---|
| 15–20% | 1 | 17.1 | 0.0 |
| 20–25% | 3 | 22.4 | 66.7 |
| 25–30% | 16 | 28.7 | 25.0 |
| 30–35% | 159 | 33.6 | 33.3 |
| 35–40% | 1055 | 38.1 | 40.9 |
| 40–45% | 3143 | 42.8 | 45.1 |
| 45–50% | 9386 | 47.9 | 47.6 |
| 50–55% | 9386 | 52.1 | 52.4 |
| 55–60% | 3143 | 57.2 | 54.9 |
| 60–65% | 1055 | 61.9 | 59.1 |
| 65–70% | 159 | 66.4 | 66.7 |
| 70–75% | 16 | 71.3 | 75.0 |
| 75–80% | 3 | 77.6 | 33.3 |
| 80–85% | 1 | 82.9 | 100.0 |

### Superbet 2026/27: fitted on Oct 20 2026 – Nov 16 2026 (38105 lines), scored on Nov 17 2026 – Nov 29 2026 (17210 lines)

How well the chances predict the results (lower is better):

| chances | log loss | Brier |
|---|---|---|
| Market (margin-free price) | 0.6849 | 0.2459 |
| Uncalibrated model | 0.6893 | 0.2480 |
| Calibrated model | 0.6843 | 0.2456 |

Betting the unseen lines (1 unit each, at the line's odds):

| strategy | bets | hit % | ci low % | ci high % | ROI % | avg odds |
|---|---|---|---|---|---|---|
| Always Under | 17210 | 51.5 | 50.8 | 52.3 | -5.7 | 1.9 |
| Always Over | 17210 | 48.5 | 47.7 | 49.2 | -10.0 | 1.9 |
| Calibrated pick, every line | 17210 | 53.9 | 53.1 | 54.6 | -5.2 | 1.8 |
| Calibrated pick, edge > 0 | 24 | 41.7 | 24.5 | 61.2 | -31.5 | 1.7 |

Signal efficiency: every line whose calibrated edge reaches the threshold (cumulative):

| edge ≥ pp | expected % | bets | hit % | ci low % | ci high % | ROI % | avg odds | break-even % | nights |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 59.1 | 24 | 41.7 | 24.5 | 61.2 | -31.5 | 1.7 | 58.8 | 8 |
| 1 | 60.9 | 2 | 50.0 | 9.5 | 90.5 | -16.5 | 1.7 | 59.7 | 2 |
| 2 | – | 0 | – | – | – | – | – | – | 0 |
| 3 | – | 0 | – | – | – | – | – | – | 0 |
| 4 | – | 0 | – | – | – | – | – | – | 0 |
| 5 | – | 0 | – | – | – | – | – | – | 0 |

Calibration on the unseen lines (both sides of every line):

| chance | rows | predicted % | won % |
|---|---|---|---|
| 10–15% | 6 | 13.2 | 16.7 |
| 15–20% | 12 | 17.8 | 16.7 |
| 20–25% | 41 | 22.6 | 29.3 |
| 25–30% | 88 | 27.9 | 27.3 |
| 30–35% | 579 | 32.9 | 32.1 |
| 35–40% | 1923 | 37.9 | 40.3 |
| 40–45% | 4324 | 42.8 | 42.5 |
| 45–50% | 10237 | 47.8 | 47.8 |
| 50–55% | 10237 | 52.2 | 52.2 |
| 55–60% | 4324 | 57.2 | 57.5 |
| 60–65% | 1923 | 62.1 | 59.7 |
| 65–70% | 579 | 67.1 | 67.9 |
| 70–75% | 88 | 72.1 | 72.7 |
| 75–80% | 41 | 77.4 | 70.7 |
| 80–85% | 12 | 82.2 | 83.3 |
| 85–90% | 6 | 86.8 | 83.3 |

### 🟢 threshold

No 🟢: none of the thresholds +1, +2, +3, +4, +5 pp had 50+ picks over 10+ unseen Superbet nights that won more often than break-even at the low end of the 95% range. Lines with a positive edge get 🟡 (an estimated edge, not a validated one).

Selection policy: one bet per line (its last fetch before tip-off), the calibrated pick's side, 1 unit at that fetch's odds. The threshold is chosen on the same held-out nights it's judged on, among 5 candidates, and re-chosen as nights settle: exploratory, not a proven betting advantage.

## Used by the dashboards (fitted on every line)

a = 1.142, b = 0.171, c = 0.000, d = 0.000 (169292 line sides); no 🟢; Superbet lines through 2026-11-29

## Game markets (not calibrated)

4828 settled main-line outcomes on 38 nights (Oct 21 2026 – Nov 29 2026); a calibration is fitted from 300+ outcomes on 10+ nights. Until then game outcomes get no 🟢 / 🟡 and no stake: the model's edges are estimates for research.

How well the chances predict the results (lower is better; both sides of each market count, so the rows aren't independent):

| chances | log loss | Brier |
|---|---|---|
| Market (margin-free price) | 0.6774 | 0.2427 |
| Game model | 0.7434 | 0.2690 |

Betting every outcome whose model edge reached the threshold (1 unit at the saved odds):

| bets | n | nights | expected % | hit % | ci low % | ci high % | break-even % | ROI % |
|---|---|---|---|---|---|---|---|---|
| edge > 0 | 2087 | 38 | 67.1 | 51.2 | 49.1 | 53.4 | 52.8 | -3.6 |
| edge ≥ +5 pp (the old 🟢) | 1644 | 37 | 70.1 | 50.3 | 47.9 | 52.7 | 52.6 | -5.0 |

By market:

| market | outcomes | model log loss | market log loss |
|---|---|---|---|
| AWAY_TOTAL | 1142 | 0.7474 | 0.6886 |
| HOME_TOTAL | 1172 | 0.7438 | 0.6900 |
| ML | 574 | 0.6809 | 0.5865 |
| SPREAD | 516 | 0.7932 | 0.6923 |
| TOTAL | 1424 | 0.7469 | 0.6894 |
