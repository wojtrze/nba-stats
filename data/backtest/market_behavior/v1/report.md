# Market behaviour experiment: offer exposure × last-game surprise (Superbet PTS, T−60)

Configuration `v1`, hash `c1468b2bdda4`; current model `2026-11-20-minutes` (B1). Offline replay on the saved snapshots: no production file, model, calibration, decision or stake was changed.

## Verdict: `inconclusive`

- primary band has 32 settled picks per model at most (< 50)

Read on the final test block: 10 nights, 416 settled common lines, ≥ 32 settled picks per model in the primary band (1.85–2.00). Thresholds frozen in the configuration before the run: log loss −0.002 per line, hit rate +3.0 pp, at least 8 nights / 300 lines / 50 picks.

## Decision moment

`decision_at = tip-off − 60 min + 5 min`. A scheduled slot's `fetched_at` is the slot's start; Superbet is read after RotoWire within 4 min (`RUN_DEADLINE`), so a read counts as available 5 min after its stamp and the T−60 slot's read is the latest one a decision may use. RotoWire and every other input are cut at the same moment. The confirming read may be at most 20 min older than the decision. Stats: games of earlier ET dates only (the game logs carry no availability time). This is a replay: it shows what could have been computed then, not that a prediction was saved then.

## T−60 coverage

| step | count |
|---|---|
| events | 333 |
| events with read before decision | 315 |
| events fresh | 123 |
| nights fresh | 26 |
| candidate lines | 4138 |
| cohort lines | 1603 |

Candidate lines (every PTS line seen by a confirming read or before it) and why they're out:

| reason | lines |
|---|---|
| in cohort | 1603 |
| stale_confirmation | 2418 |
| not_offered_at_confirmation | 2 |
| withdrawn | 115 |

Cohort labels: settled 1588, void 15, pending 0, unresolved 0 (void / pending / unresolved are never losses and get no replacement). Over rate of settled lines: 49.8%. Nights 2026-10-21 – 2026-12-04.

Sources of the confirming read: quotes 1532, snapshot 71. Every prediction is `historical_replay` (computed now from data cut at the decision); none is taken from a prediction recorded live.

## Features

Coverage and distribution on the cohort (no outcomes involved). Missing values are never zeros; each has a missing flag in B3.

| feature | available | mean | p10 | median | p90 |
|---|---|---|---|---|---|
| offer_exposure_prior | 858 / 1603 | 0.874 | 0.500 | 1.000 | 1.000 |
| last_game_surprise | 1536 / 1603 | -0.167 | -6.835 | -0.733 | 7.468 |
| min_dev (diagnostic) | 1536 / 1603 | 0.554 | -5.936 | 0.656 | 6.770 |
| fga_dev (diagnostic) | 1536 / 1603 | -0.108 | -4.006 | -0.198 | 3.769 |

Both features available: 858 lines. Exposure: denominator ≥ 3 earlier qualifying games (mean numerator 2.68, denominator 3.08, games of unknown pool membership 0). Exposure in the offer is not fan popularity or betting volume.

## Walk-forward blocks

Whole NBA nights; the first 10 settled nights only train, then blocks of 3 nights anchored at the first night, each predicted by models fitted on the nights before it. The final test is the last whole blocks covering at least max(8, 30% of the nights). Nothing was tuned on the development blocks: every setting is in the configuration. One disclosed change was made after a first run and before the first commit (see config.py): the final test was the last 8 nights exactly, which let a night added later move earlier blocks; that run was also `inconclusive`.

| segment | block nights | trained on | B1 pool |
|---|---|---|---|
| development | 2026-11-14 – 2026-11-16 (3) | 768 lines, 10 nights through 2026-11-13 | 63269 lines (Superbet through 2026-11-13) |
| development | 2026-11-19 – 2026-11-21 (3) | 971 lines, 13 nights through 2026-11-16 | 70516 lines (Superbet through 2026-11-18) |
| final | 2026-11-22 – 2026-11-24 (3) | 1172 lines, 16 nights through 2026-11-21 | 74319 lines (Superbet through 2026-11-21) |
| final | 2026-11-25 – 2026-11-29 (3) | 1332 lines, 19 nights through 2026-11-24 | 77974 lines (Superbet through 2026-11-24) |
| final | 2026-11-30 – 2026-12-03 (3) | 1408 lines, 22 nights through 2026-11-29 | 84646 lines (Superbet through 2026-11-29) |
| final | 2026-12-04 – 2026-12-04 (1) | 1561 lines, 25 nights through 2026-12-03 | 89894 lines (Superbet through 2026-12-03) |

Last block's B3 terms (standardised; ridge λ = 2.0 on the new terms): intercept +0.029, slope +0.265, z_exp -0.187, z_surp +0.056, z_int -0.086, exp_missing -0.089, surprise_missing +0.134. B2: intercept -0.007, slope 0.269. B1 calibration: a 1.146, b 0.179.

B1: the current model's raw chance replayed at each decision (games before the night, RotoWire by the decision, an explicit calibration so calibration.json is never read), calibrated per block on what production pools: Unibet 2022/23 and the Superbet lines settled before the block.

Replay check: on 1036 lines whose confirming read was a priced snapshot with the same line and odds, B1's raw chance matches the production replay within 0.5 pp on 100% (median |Δ| 0.00 pp, max 0.00 pp). A difference can only come from an input, e.g. a RotoWire version saved between the read and the decision.

## Final test block

### Forecast

**All cohort lines (missing values flagged)**: 416 settled lines, 10 nights.

| model | log loss | Brier |
|---|---|---|
| B0 | 0.6931 | 0.2500 |
| B1 | 0.6941 | 0.2505 |
| B2 | 0.6941 | 0.2505 |
| B3 | 0.6977 | 0.2521 |

| B3 − … | Δ log loss [95%] | Δ Brier [95%] |
|---|---|---|
| B0 | +0.0046 [-0.0097, +0.0141] | +0.0021 [-0.0047, +0.0067] |
| B1 | +0.0036 [-0.0106, +0.0130] | +0.0016 [-0.0052, +0.0062] |
| B2 | +0.0036 [-0.0092, +0.0130] | +0.0016 [-0.0045, +0.0060] |

**Common cohort: both features available**: 388 settled lines, 10 nights.

| model | log loss | Brier |
|---|---|---|
| B0 | 0.6932 | 0.2500 |
| B1 | 0.6938 | 0.2503 |
| B2 | 0.6940 | 0.2505 |
| B3 | 0.6979 | 0.2522 |

| B3 − … | Δ log loss [95%] | Δ Brier [95%] |
|---|---|---|
| B0 | +0.0047 [-0.0106, +0.0151] | +0.0022 [-0.0052, +0.0072] |
| B1 | +0.0041 [-0.0113, +0.0143] | +0.0019 [-0.0055, +0.0069] |
| B2 | +0.0039 [-0.0099, +0.0141] | +0.0017 [-0.0048, +0.0066] |

A gain on all lines that isn't on the common cohort comes from the missing flags, not from exposure or surprise, and isn't evidence for them.

Calibration (deciles of each model's predicted Over chance):

| model | decile | lines | predicted % | observed % |
|---|---|---|---|---|
| B0 | 1 | 42 | 47.1 | 57.1 |
| B0 | 2 | 42 | 48.0 | 52.4 |
| B0 | 3 | 41 | 48.5 | 43.9 |
| B0 | 4 | 42 | 49.0 | 47.6 |
| B0 | 5 | 41 | 49.6 | 53.7 |
| B0 | 6 | 42 | 50.2 | 54.8 |
| B0 | 7 | 41 | 50.7 | 48.8 |
| B0 | 8 | 42 | 51.3 | 57.1 |
| B0 | 9 | 41 | 52.0 | 53.7 |
| B0 | 10 | 42 | 52.9 | 57.1 |
| B1 | 1 | 42 | 46.2 | 54.8 |
| B1 | 2 | 42 | 47.4 | 47.6 |
| B1 | 3 | 41 | 48.2 | 56.1 |
| B1 | 4 | 42 | 48.9 | 42.9 |
| B1 | 5 | 41 | 49.5 | 58.5 |
| B1 | 6 | 42 | 50.2 | 47.6 |
| B1 | 7 | 41 | 50.8 | 58.5 |
| B1 | 8 | 42 | 51.5 | 45.2 |
| B1 | 9 | 41 | 52.2 | 61.0 |
| B1 | 10 | 42 | 53.8 | 54.8 |
| B2 | 1 | 42 | 48.2 | 54.8 |
| B2 | 2 | 42 | 48.5 | 59.5 |
| B2 | 3 | 41 | 48.8 | 61.0 |
| B2 | 4 | 42 | 49.0 | 35.7 |
| B2 | 5 | 41 | 49.1 | 46.3 |
| B2 | 6 | 42 | 49.2 | 42.9 |
| B2 | 7 | 41 | 49.4 | 48.8 |
| B2 | 8 | 42 | 49.5 | 57.1 |
| B2 | 9 | 41 | 49.7 | 65.9 |
| B2 | 10 | 42 | 50.1 | 54.8 |
| B3 | 1 | 42 | 44.9 | 54.8 |
| B3 | 2 | 42 | 45.7 | 47.6 |
| B3 | 3 | 41 | 46.5 | 53.7 |
| B3 | 4 | 42 | 47.3 | 54.8 |
| B3 | 5 | 41 | 47.6 | 48.8 |
| B3 | 6 | 42 | 47.9 | 61.9 |
| B3 | 7 | 41 | 48.3 | 51.2 |
| B3 | 8 | 42 | 49.6 | 50.0 |
| B3 | 9 | 41 | 52.8 | 41.5 |
| B3 | 10 | 42 | 61.1 | 61.9 |

### Selection: at most one pick per game

Each model takes the side with its highest chance to win among the game's lines in the band, at the game's own decision moment; ties go to the higher odds, then the lower player id, then Over. Bands are separate scenarios, never summed. Hit % is of settled picks; Δ odds shows how much of a difference in hit rate is just shorter prices.

**Odds 1.70–1.85** — 33 games had a side in the band.

| model | picks | settled | wins | voids | open | hit % | coverage % | avg odds | break-even net % | ROI net % |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 33 | 33 | 19 | 0 | 0 | 57.6 | 100 | 1.753 | 64.8 | -11.2 |
| B1 | 33 | 33 | 14 | 0 | 0 | 42.4 | 100 | 1.769 | 64.2 | -33.9 |
| B2 | 33 | 33 | 15 | 0 | 0 | 45.5 | 100 | 1.770 | 64.2 | -29.2 |
| B3 | 33 | 33 | 17 | 0 | 0 | 51.5 | 100 | 1.794 | 63.4 | -18.8 |

| B3 − … | Δ hit pp | Δ (hit − break-even) pp | Δ avg odds |
|---|---|---|---|
| B0 | -6.1 [-27.8, +17.2] | -4.6 [-26.5, +18.8] | +0.041 [+0.030, +0.049] |
| B1 | +9.1 [-7.7, +24.2] | +10.0 [-6.8, +25.1] | +0.025 [+0.011, +0.036] |
| B2 | +6.1 [-14.0, +26.9] | +6.9 [-13.2, +27.6] | +0.024 [+0.012, +0.036] |

**Odds 1.85–2.00 (primary: the verdict is read here)** — 33 games had a side in the band.

| model | picks | settled | wins | voids | open | hit % | coverage % | avg odds | break-even net % | ROI net % |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 33 | 33 | 17 | 0 | 0 | 51.5 | 100 | 1.852 | 61.4 | -16.0 |
| B1 | 33 | 33 | 17 | 0 | 0 | 51.5 | 100 | 1.867 | 60.9 | -15.7 |
| B2 | 33 | 33 | 18 | 0 | 0 | 54.5 | 100 | 1.858 | 61.2 | -10.8 |
| B3 | 33 | 32 | 16 | 1 | 0 | 50.0 | 100 | 1.901 | 59.8 | -16.3 |

| B3 − … | Δ hit pp | Δ (hit − break-even) pp | Δ avg odds |
|---|---|---|---|
| B0 | -1.5 [-27.0, +16.7] | +0.0 [-25.5, +18.5] | +0.048 [+0.030, +0.066] |
| B1 | -1.5 [-15.8, +9.7] | -0.5 [-14.7, +10.3] | +0.033 [+0.011, +0.056] |
| B2 | -4.5 [-19.8, +5.9] | -3.2 [-18.2, +7.0] | +0.042 [+0.023, +0.061] |

**Odds 2.00–2.30** — 14 games had a side in the band.

| model | picks | settled | wins | voids | open | hit % | coverage % | avg odds | break-even net % | ROI net % |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 14 | 14 | 4 | 0 | 0 | 28.6 | 100 | 2.022 | 56.2 | -47.9 |
| B1 | 14 | 14 | 4 | 0 | 0 | 28.6 | 100 | 2.022 | 56.2 | -47.9 |
| B2 | 14 | 14 | 5 | 0 | 0 | 35.7 | 100 | 2.022 | 56.2 | -35.3 |
| B3 | 14 | 14 | 6 | 0 | 0 | 42.9 | 100 | 2.022 | 56.2 | -22.7 |

| B3 − … | Δ hit pp | Δ (hit − break-even) pp | Δ avg odds |
|---|---|---|---|
| B0 | +14.3 [+0.0, +31.2] | +14.3 [+0.0, +31.2] | +0.000 [+0.000, +0.000] |
| B1 | +14.3 [+0.0, +31.2] | +14.3 [+0.0, +31.2] | +0.000 [+0.000, +0.000] |
| B2 | +7.1 [+0.0, +21.4] | +7.1 [+0.0, +21.4] | +0.000 [+0.000, +0.000] |

### Net return (superbet_standard: 12% of the stake kept)

| odds band | model | settled | ROI net % | B3 − model ROI pp [95%] |
|---|---|---|---|---|
| 1.70–1.85 | B0 | 33 | -11.2 | -7.6 [-41.9, +28.9] |
| 1.70–1.85 | B1 | 33 | -33.9 | +15.1 [-10.9, +38.5] |
| 1.70–1.85 | B2 | 33 | -29.2 | +10.4 [-21.0, +42.6] |
| 1.70–1.85 | B3 | 33 | -18.8 |  |
| 1.85–2.00 | B0 | 33 | -16.0 | -0.3 [-42.4, +29.9] |
| 1.85–2.00 | B1 | 33 | -15.7 | -0.6 [-24.2, +17.2] |
| 1.85–2.00 | B2 | 33 | -10.8 | -5.5 [-30.5, +11.5] |
| 1.85–2.00 | B3 | 32 | -16.3 |  |
| 2.00–2.30 | B0 | 14 | -47.9 | +25.1 [+0.0, +55.0] |
| 2.00–2.30 | B1 | 14 | -47.9 | +25.1 [+0.0, +55.0] |
| 2.00–2.30 | B2 | 14 | -35.3 | +12.6 [+0.0, +37.7] |
| 2.00–2.30 | B3 | 14 | -22.7 |  |

## Development blocks (diagnostic only)

### Forecast

**All cohort lines (missing values flagged)**: 404 settled lines, 6 nights.

| model | log loss | Brier |
|---|---|---|
| B0 | 0.6926 | 0.2497 |
| B1 | 0.6935 | 0.2502 |
| B2 | 0.6948 | 0.2508 |
| B3 | 0.6979 | 0.2521 |

| B3 − … | Δ log loss [95%] | Δ Brier [95%] |
|---|---|---|
| B0 | +0.0053 [-0.0092, +0.0191] | +0.0023 [-0.0044, +0.0088] |
| B1 | +0.0044 [-0.0120, +0.0191] | +0.0019 [-0.0059, +0.0089] |
| B2 | +0.0031 [-0.0115, +0.0162] | +0.0013 [-0.0055, +0.0072] |

**Common cohort: both features available**: 338 settled lines, 6 nights.

| model | log loss | Brier |
|---|---|---|
| B0 | 0.6918 | 0.2493 |
| B1 | 0.6934 | 0.2501 |
| B2 | 0.6931 | 0.2500 |
| B3 | 0.6971 | 0.2516 |

| B3 − … | Δ log loss [95%] | Δ Brier [95%] |
|---|---|---|
| B0 | +0.0053 [-0.0142, +0.0234] | +0.0023 [-0.0068, +0.0110] |
| B1 | +0.0037 [-0.0179, +0.0242] | +0.0015 [-0.0090, +0.0110] |
| B2 | +0.0039 [-0.0134, +0.0197] | +0.0016 [-0.0065, +0.0090] |

A gain on all lines that isn't on the common cohort comes from the missing flags, not from exposure or surprise, and isn't evidence for them.

### Selection: at most one pick per game

Each model takes the side with its highest chance to win among the game's lines in the band, at the game's own decision moment; ties go to the higher odds, then the lower player id, then Over. Bands are separate scenarios, never summed. Hit % is of settled picks; Δ odds shows how much of a difference in hit rate is just shorter prices.

**Odds 1.70–1.85** — 31 games had a side in the band.

| model | picks | settled | wins | voids | open | hit % | coverage % | avg odds | break-even net % | ROI net % |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 31 | 30 | 11 | 1 | 0 | 36.7 | 100 | 1.752 | 64.9 | -43.4 |
| B1 | 31 | 30 | 16 | 1 | 0 | 53.3 | 100 | 1.765 | 64.4 | -17.0 |
| B2 | 31 | 31 | 16 | 0 | 0 | 51.6 | 100 | 1.823 | 62.4 | -17.3 |
| B3 | 31 | 31 | 17 | 0 | 0 | 54.8 | 100 | 1.797 | 63.2 | -13.3 |

| B3 − … | Δ hit pp | Δ (hit − break-even) pp | Δ avg odds |
|---|---|---|---|
| B0 | +18.2 [-3.9, +34.2] | +19.8 [-2.3, +36.1] | +0.046 [+0.034, +0.056] |
| B1 | +1.5 [-17.6, +18.2] | +2.6 [-16.7, +19.5] | +0.032 [+0.017, +0.049] |
| B2 | +3.2 [-11.6, +22.6] | +2.3 [-12.8, +21.8] | -0.025 [-0.034, -0.015] |

**Odds 1.85–2.00 (primary: the verdict is read here)** — 31 games had a side in the band.

| model | picks | settled | wins | voids | open | hit % | coverage % | avg odds | break-even net % | ROI net % |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 31 | 31 | 12 | 0 | 0 | 38.7 | 100 | 1.851 | 61.4 | -37.0 |
| B1 | 31 | 31 | 20 | 0 | 0 | 64.5 | 100 | 1.862 | 61.0 | +5.9 |
| B2 | 31 | 30 | 16 | 1 | 0 | 53.3 | 100 | 1.957 | 58.1 | -8.1 |
| B3 | 31 | 30 | 15 | 1 | 0 | 50.0 | 100 | 1.897 | 59.9 | -16.8 |

| B3 − … | Δ hit pp | Δ (hit − break-even) pp | Δ avg odds |
|---|---|---|---|
| B0 | +11.3 [-11.8, +32.2] | +12.8 [-10.3, +33.8] | +0.047 [+0.037, +0.054] |
| B1 | -14.5 [-28.0, +9.8] | -13.4 [-27.0, +11.1] | +0.035 [+0.022, +0.045] |
| B2 | -3.3 [-23.1, +20.4] | -5.2 [-25.1, +18.7] | -0.059 [-0.069, -0.052] |

**Odds 2.00–2.30** — 13 games had a side in the band.

| model | picks | settled | wins | voids | open | hit % | coverage % | avg odds | break-even net % | ROI net % |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 13 | 13 | 7 | 0 | 0 | 53.8 | 100 | 2.033 | 55.9 | -4.1 |
| B1 | 13 | 13 | 8 | 0 | 0 | 61.5 | 100 | 2.033 | 55.9 | +9.5 |
| B2 | 13 | 13 | 8 | 0 | 0 | 61.5 | 100 | 2.033 | 55.9 | +9.5 |
| B3 | 13 | 13 | 9 | 0 | 0 | 69.2 | 100 | 2.033 | 55.9 | +23.0 |

| B3 − … | Δ hit pp | Δ (hit − break-even) pp | Δ avg odds |
|---|---|---|---|
| B0 | +15.4 [+0.0, +33.3] | +15.4 [+0.0, +33.3] | +0.000 [+0.000, +0.000] |
| B1 | +7.7 [+0.0, +25.0] | +7.7 [+0.0, +25.0] | +0.000 [+0.000, +0.000] |
| B2 | +7.7 [+0.0, +25.0] | +7.7 [+0.0, +25.0] | +0.000 [+0.000, +0.000] |

### Net return (superbet_standard: 12% of the stake kept)

| odds band | model | settled | ROI net % | B3 − model ROI pp [95%] |
|---|---|---|---|---|
| 1.70–1.85 | B0 | 30 | -43.4 | +30.1 [-4.5, +55.4] |
| 1.70–1.85 | B1 | 30 | -17.0 | +3.7 [-26.6, +30.2] |
| 1.70–1.85 | B2 | 31 | -17.3 | +3.9 [-20.2, +34.9] |
| 1.70–1.85 | B3 | 31 | -13.3 |  |
| 1.85–2.00 | B0 | 31 | -37.0 | +20.2 [-17.4, +55.4] |
| 1.85–2.00 | B1 | 31 | +5.9 | -22.7 [-45.4, +18.3] |
| 1.85–2.00 | B2 | 30 | -8.1 | -8.7 [-42.3, +31.7] |
| 1.85–2.00 | B3 | 30 | -16.8 |  |
| 2.00–2.30 | B0 | 13 | -4.1 | +27.1 [+0.0, +58.7] |
| 2.00–2.30 | B1 | 13 | +9.5 | +13.5 [+0.0, +44.0] |
| 2.00–2.30 | B2 | 13 | +9.5 | +13.5 [+0.0, +44.0] |
| 2.00–2.30 | B3 | 13 | +23.0 |  |

## What this does not settle

- Exposure in the offer is Superbet's choice of whom to price, not how popular a player is or how much is bet on him.
- A suspended market and an unoffered one look the same in the saved reads (only active odds are saved); a read missing for a game makes its exposure unknown, never lower.
- It's a replay on data saved by an app that ran when the computer was on: games without a fresh T−60 read are missing, and they aren't missing at random (late nights, sleeping laptop).
- The stats have no availability time; only games of earlier ET dates are used.
- Hit rate and log loss are on a few weeks of one bookmaker and one market; a better hit rate at the same odds is not a better return after the 12% stake tax, and neither is a better log loss.
- Nothing here changes the production model, the decisions, ADMITTED_THRESHOLD, the calibration or the stakes.
