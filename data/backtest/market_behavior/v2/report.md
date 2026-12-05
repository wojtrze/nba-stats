# Market behaviour experiment: offer exposure × last-game surprise (Superbet PTS, T−60)

Configuration `v2`, hash `b29bb1907c06`; current model `2026-11-20-minutes` (B1). Offline replay on the saved snapshots: no production file, model, calibration, decision or stake was changed.

## Verdict: `inconclusive`

- primary band: the model with the fewest settled picks has 36 (< 50)

Read on the final test block: 9 nights, 465 settled lines every model priced, 36 settled picks for the model with the fewest in the primary band (1.85–2.00). Thresholds frozen in the configuration before the run: log loss −0.002 per line, hit rate +3.0 pp, at least 8 nights / 300 lines (all settled lines every model priced, with or without the features) / 50 picks.

## Decision moment

`decision_at = tip-off − 60 min + 5 min`. A scheduled slot's `fetched_at` is the slot's start; Superbet is read after RotoWire within 4 min (`RUN_DEADLINE`), so a read counts as available 5 min after its stamp and the T−60 slot's read is the latest one a decision may use; a run that data/run_log.csv shows lasting longer (the computer slept through it) counts only from its end. RotoWire and every other input are cut at the same moment. The confirming read may be at most 20 min older than the decision. Stats: games of earlier ET dates only (the game logs carry no availability time). This is a replay: it shows what could have been computed then, not that a prediction was saved then.

Since v2: a T−60 slot stamped up to 2 min after tip−60 (the loop got to it late) moves that game's decision to when the read became available, and every input is cut there; a scheduled read with no row in data/run_log.csv (within 5 s of its stamp) is never used, since a run killed before it logged could have read at any time; a trailing walk-forward block is scored only once it has all its nights. Every version leaves out games whose Superbet tip-off time changed between reads.

## T−60 coverage

| step | count |
|---|---|
| events | 335 |
| events with read before decision | 312 |
| events with a read held back by a long or unlogged run | 23 |
| events whose decision moved with a late slot stamp | 9 |
| fresh confirming reads without a run log row (snapshots before Nov 1) | 2 |
| events fresh | 129 |
| nights fresh | 26 |
| candidate lines | 4077 |
| cohort lines | 1679 |

Candidate lines (every PTS line seen by a confirming read or before it) and why they're out:

| reason | lines |
|---|---|
| in cohort | 1679 |
| stale_confirmation | 2278 |
| not_offered_at_confirmation | 2 |
| withdrawn | 118 |

Cohort labels: settled 1664, void 15, pending 0, unresolved 0 (void / pending / unresolved are never losses and get no replacement). Over rate of settled lines: 49.6%. Nights 2026-10-21 – 2026-12-04.

Sources of the confirming read: quotes 1608, snapshot 71. Every prediction is `historical_replay` (computed now from data cut at the decision); none is taken from a prediction recorded live.

## Features

Coverage and distribution on the cohort (no outcomes involved). Missing values are never zeros; each has a missing flag in B3.

| feature | available | mean | p10 | median | p90 |
|---|---|---|---|---|---|
| offer_exposure_prior | 935 / 1679 | 0.876 | 0.500 | 1.000 | 1.000 |
| last_game_surprise | 1612 / 1679 | -0.180 | -6.879 | -0.733 | 7.377 |
| min_dev (diagnostic) | 1612 / 1679 | 0.579 | -5.933 | 0.700 | 6.702 |
| fga_dev (diagnostic) | 1612 / 1679 | -0.088 | -3.989 | -0.171 | 3.795 |

Both features available: 935 lines. Exposure: denominator ≥ 3 earlier qualifying games (mean numerator 2.84, denominator 3.25, games of unknown pool membership 0). Exposure in the offer is not fan popularity or betting volume.

## Walk-forward blocks

Whole NBA nights; the first 10 settled nights only train, then blocks of 3 nights anchored at the first night, each predicted by models fitted on the nights before it. The final test is the last whole blocks covering at least max(8, 30% of the nights). Nothing was tuned on the development blocks: every setting is in the configuration. Two disclosed changes were made after a first development run, before the outputs were committed (config.py): (1) the final test was the last 8 nights exactly, which let a night added later move earlier blocks; that run was also `inconclusive`, but its final-block B3 − B2 log loss had the other sign from the anchored grid's (−0.0030 [−0.0147, +0.0062] against +0.0036 [−0.0092, +0.0130]; both include 0): read the sign as noise; (2) reads of runs that the run log shows lasting longer than the allowance count only once the run ended.

| segment | block nights | trained on | B1 pool |
|---|---|---|---|
| development | 2026-11-14 – 2026-11-16 (3) | 768 lines, 10 nights through 2026-11-13 | 63269 lines (Superbet through 2026-11-13) |
| development | 2026-11-19 – 2026-11-21 (3) | 971 lines, 13 nights through 2026-11-16 | 70516 lines (Superbet through 2026-11-18) |
| final | 2026-11-22 – 2026-11-24 (3) | 1172 lines, 16 nights through 2026-11-21 | 74319 lines (Superbet through 2026-11-21) |
| final | 2026-11-25 – 2026-11-29 (3) | 1369 lines, 19 nights through 2026-11-24 | 77974 lines (Superbet through 2026-11-24) |
| final | 2026-11-30 – 2026-12-03 (3) | 1499 lines, 22 nights through 2026-11-29 | 84646 lines (Superbet through 2026-11-29) |

Last block's B3 terms (standardised; ridge λ = 2.0 on the new terms): intercept -0.018, slope +0.261, z_exp -0.168, z_surp +0.039, z_int -0.079, exp_missing -0.059, surprise_missing +0.149. B2: intercept -0.039, slope 0.262. B1 calibration: a 1.142, b 0.171.

B1: the current model's raw chance replayed at each decision (games before the night, RotoWire by the decision, an explicit calibration so calibration.json is never read), calibrated per block on what production pools: Unibet 2022/23 and the Superbet lines settled before the block.

Replay check: on 1036 lines whose confirming read was a priced snapshot with the same line and odds, B1's raw chance matches the production replay within 0.5 pp on 100% (median |Δ| 0.00 pp, max 0.00 pp). A difference can only come from an input, e.g. a RotoWire version saved between the read and the decision.

## Final test block

### Forecast

**All settled lines every model priced (missing features flagged)**: 465 settled lines, 9 nights.

| model | log loss | Brier |
|---|---|---|
| B0 | 0.6935 | 0.2502 |
| B1 | 0.6945 | 0.2507 |
| B2 | 0.6941 | 0.2505 |
| B3 | 0.6980 | 0.2523 |

| B3 − … | Δ log loss [95%] | Δ Brier [95%] |
|---|---|---|
| B0 | +0.0045 [-0.0072, +0.0131] | +0.0021 [-0.0036, +0.0061] |
| B1 | +0.0036 [-0.0082, +0.0123] | +0.0016 [-0.0040, +0.0057] |
| B2 | +0.0039 [-0.0067, +0.0124] | +0.0018 [-0.0033, +0.0057] |

**Only the lines with both features available**: 438 settled lines, 9 nights.

| model | log loss | Brier |
|---|---|---|
| B0 | 0.6936 | 0.2502 |
| B1 | 0.6943 | 0.2506 |
| B2 | 0.6941 | 0.2505 |
| B3 | 0.6982 | 0.2524 |

| B3 − … | Δ log loss [95%] | Δ Brier [95%] |
|---|---|---|
| B0 | +0.0046 [-0.0078, +0.0139] | +0.0021 [-0.0039, +0.0065] |
| B1 | +0.0040 [-0.0087, +0.0133] | +0.0018 [-0.0043, +0.0062] |
| B2 | +0.0041 [-0.0069, +0.0132] | +0.0019 [-0.0034, +0.0061] |

A gain on all lines that doesn't hold on the lines with both features comes from the missing flags, not from exposure or surprise, and isn't evidence for them.

Calibration (deciles of each model's predicted Over chance):

| model | decile | lines | predicted % | observed % |
|---|---|---|---|---|
| B0 | 1 | 47 | 47.2 | 57.4 |
| B0 | 2 | 46 | 48.1 | 50.0 |
| B0 | 3 | 47 | 48.6 | 44.7 |
| B0 | 4 | 46 | 49.0 | 52.2 |
| B0 | 5 | 47 | 49.6 | 51.1 |
| B0 | 6 | 46 | 50.2 | 45.7 |
| B0 | 7 | 46 | 50.7 | 50.0 |
| B0 | 8 | 47 | 51.3 | 53.2 |
| B0 | 9 | 46 | 52.0 | 52.2 |
| B0 | 10 | 47 | 52.9 | 59.6 |
| B1 | 1 | 47 | 46.2 | 53.2 |
| B1 | 2 | 46 | 47.4 | 50.0 |
| B1 | 3 | 47 | 48.1 | 61.7 |
| B1 | 4 | 46 | 48.8 | 43.5 |
| B1 | 5 | 47 | 49.5 | 51.1 |
| B1 | 6 | 46 | 50.1 | 41.3 |
| B1 | 7 | 46 | 50.7 | 56.5 |
| B1 | 8 | 47 | 51.4 | 46.8 |
| B1 | 9 | 46 | 52.1 | 58.7 |
| B1 | 10 | 47 | 53.7 | 53.2 |
| B2 | 1 | 47 | 48.1 | 53.2 |
| B2 | 2 | 46 | 48.4 | 52.2 |
| B2 | 3 | 47 | 48.6 | 55.3 |
| B2 | 4 | 46 | 48.7 | 54.3 |
| B2 | 5 | 47 | 48.9 | 40.4 |
| B2 | 6 | 46 | 49.0 | 50.0 |
| B2 | 7 | 46 | 49.1 | 43.5 |
| B2 | 8 | 47 | 49.3 | 53.2 |
| B2 | 9 | 46 | 49.5 | 65.2 |
| B2 | 10 | 47 | 49.8 | 48.9 |
| B3 | 1 | 47 | 44.8 | 53.2 |
| B3 | 2 | 46 | 45.6 | 47.8 |
| B3 | 3 | 47 | 46.2 | 57.4 |
| B3 | 4 | 46 | 47.0 | 54.3 |
| B3 | 5 | 47 | 47.4 | 53.2 |
| B3 | 6 | 46 | 47.7 | 52.2 |
| B3 | 7 | 46 | 48.1 | 45.7 |
| B3 | 8 | 47 | 49.1 | 48.9 |
| B3 | 9 | 46 | 51.9 | 47.8 |
| B3 | 10 | 47 | 60.1 | 55.3 |

### Selection: at most one pick per game

Each model takes the side with its highest chance to win among the game's lines in the band, at the game's own decision moment; ties go to the higher odds, then the lower player id, then Over. Bands are separate scenarios, never summed. Hit % is of settled picks; Δ odds shows how much of a difference in hit rate is just shorter prices.

**Odds 1.70–1.85** — 37 games had a side in the band.

| model | picks | settled | wins | voids | open | hit % | coverage % | avg odds | break-even net % | ROI net % |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 37 | 37 | 22 | 0 | 0 | 59.5 | 100 | 1.753 | 64.8 | -8.3 |
| B1 | 37 | 37 | 16 | 0 | 0 | 43.2 | 100 | 1.769 | 64.3 | -32.7 |
| B2 | 37 | 37 | 17 | 0 | 0 | 45.9 | 100 | 1.771 | 64.2 | -28.5 |
| B3 | 37 | 37 | 22 | 0 | 0 | 59.5 | 100 | 1.794 | 63.4 | -6.3 |

| B3 − … | Δ hit pp | Δ (hit − break-even) pp | Δ avg odds |
|---|---|---|---|
| B0 | +0.0 [-15.6, +18.4] | +1.5 [-14.2, +20.0] | +0.041 [+0.031, +0.048] |
| B1 | +16.2 [+2.9, +30.0] | +17.1 [+3.6, +31.0] | +0.025 [+0.013, +0.036] |
| B2 | +13.5 [+0.0, +28.6] | +14.3 [+0.8, +29.0] | +0.023 [+0.011, +0.034] |

**Odds 1.85–2.00 (primary: the verdict is read here)** — 37 games had a side in the band.

| model | picks | settled | wins | voids | open | hit % | coverage % | avg odds | break-even net % | ROI net % |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 37 | 37 | 19 | 0 | 0 | 51.4 | 100 | 1.852 | 61.4 | -16.3 |
| B1 | 37 | 37 | 19 | 0 | 0 | 51.4 | 100 | 1.866 | 60.9 | -16.1 |
| B2 | 37 | 37 | 20 | 0 | 0 | 54.1 | 100 | 1.857 | 61.2 | -11.6 |
| B3 | 37 | 36 | 17 | 1 | 0 | 47.2 | 100 | 1.894 | 60.0 | -21.3 |

| B3 − … | Δ hit pp | Δ (hit − break-even) pp | Δ avg odds |
|---|---|---|---|
| B0 | -4.1 [-27.0, +17.4] | -2.8 [-25.8, +18.8] | +0.042 [+0.029, +0.056] |
| B1 | -4.1 [-21.7, +14.8] | -3.2 [-20.7, +15.5] | +0.028 [+0.012, +0.046] |
| B2 | -6.8 [-23.9, +13.8] | -5.7 [-22.8, +15.1] | +0.037 [+0.021, +0.053] |

**Odds 2.00–2.30** — 16 games had a side in the band.

| model | picks | settled | wins | voids | open | hit % | coverage % | avg odds | break-even net % | ROI net % |
|---|---|---|---|---|---|---|---|---|---|---|
| B0 | 16 | 16 | 4 | 0 | 0 | 25.0 | 100 | 2.021 | 56.3 | -54.4 |
| B1 | 16 | 16 | 5 | 0 | 0 | 31.2 | 100 | 2.025 | 56.1 | -43.0 |
| B2 | 16 | 16 | 6 | 0 | 0 | 37.5 | 100 | 2.025 | 56.1 | -32.0 |
| B3 | 16 | 16 | 6 | 0 | 0 | 37.5 | 100 | 2.025 | 56.1 | -32.0 |

| B3 − … | Δ hit pp | Δ (hit − break-even) pp | Δ avg odds |
|---|---|---|---|
| B0 | +12.5 [+0.0, +26.7] | +12.6 [+0.0, +26.8] | +0.004 [+0.000, +0.012] |
| B1 | +6.2 [+0.0, +20.0] | +6.2 [+0.0, +20.0] | +0.000 [+0.000, +0.000] |
| B2 | +0.0 [+0.0, +0.0] | +0.0 [+0.0, +0.0] | +0.000 [+0.000, +0.000] |

### Net return (superbet_standard: 12% of the stake kept)

| odds band | model | settled | ROI net % | B3 − model ROI pp [95%] |
|---|---|---|---|---|
| 1.70–1.85 | B0 | 37 | -8.3 | +2.1 [-22.4, +30.9] |
| 1.70–1.85 | B1 | 37 | -32.7 | +26.5 [+5.6, +48.0] |
| 1.70–1.85 | B2 | 37 | -28.5 | +22.2 [+0.9, +45.2] |
| 1.70–1.85 | B3 | 37 | -6.3 |  |
| 1.85–2.00 | B0 | 37 | -16.3 | -5.1 [-42.8, +30.6] |
| 1.85–2.00 | B1 | 37 | -16.1 | -5.3 [-34.1, +26.0] |
| 1.85–2.00 | B2 | 37 | -11.6 | -9.8 [-37.9, +24.9] |
| 1.85–2.00 | B3 | 36 | -21.3 |  |
| 2.00–2.30 | B0 | 16 | -54.4 | +22.4 [+0.0, +47.6] |
| 2.00–2.30 | B1 | 16 | -43.0 | +11.0 [+0.0, +35.2] |
| 2.00–2.30 | B2 | 16 | -32.0 | +0.0 [+0.0, +0.0] |
| 2.00–2.30 | B3 | 16 | -32.0 |  |

## Development blocks (diagnostic only)

### Forecast

**All settled lines every model priced (missing features flagged)**: 404 settled lines, 6 nights.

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

**Only the lines with both features available**: 338 settled lines, 6 nights.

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

A gain on all lines that doesn't hold on the lines with both features comes from the missing flags, not from exposure or surprise, and isn't evidence for them.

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
