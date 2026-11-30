# H3: Superbet's team totals against its player points lines

At every read of a game before tip-off (the schedule's reads rebuilt from the quote files, older games from the
dashboard's snapshots) the team's gap: Superbet's team total − the sum of its player PTS lines' medians − what the
team's other players usually score (RotoWire's out players left out, as of that read).

  a. The signal (decides): every PTS line of a team whose |gap| ≥ team_total.MIN_GAP, on the gap's side (Over when
     above 0), no profitability threshold. Counted and judged exactly as backtest/mispricing_eval's signals: once
     per game, player, bet and side at its first read where it could be taken (the next read still had the same
     line and odds not worse), after-tax CLV and ROI with 99% ranges from resampling whole nights, the registry's
     verdict.
  b. The mechanism (descriptive): at each PTS line's last read, the gap's side won − its margin-free price by
     |gap|, and per team the correlation of the gap with the players' points minus their lines and with the team's
     points minus its total (the team total should be right and the lines off, not the other way round).
  c. As a model input (descriptive, what backtest/ablation.py would ask of a new rung): on the settled PTS lines
     at their last read, the market's chance with an Over/Under bias against the same plus the line's shift (its
     share of the gap / its spread), fitted on the earlier 70% of the nights and scored on the rest; log loss minus
     the market's with a 95% range from resampling nights.

Nights up to D are recognition (the rule was written on D after looking at them); nights after D decide (at least
10). Writes data/backtest/team_total.md. The status in mispricing_status.json is set by hand.

Fixed with D: OFFSET 0 points, MIN_GAP 6, others over the team's last 10 games. A side needs about 8–11 pp over the price after tax.

## Evaluation (nights after 2026-11-20): decides

### a. The signal (after tax)

| nights | signals | not takeable | unchecked | settled | won % | ROI after tax % | ROI low | ROI high | with a close | CLV after tax % | CLV low | CLV high | verdict | why | won − price pp |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 8 | 430 | 47 | 27 | 417 | 50.8 | -17.3 | -23.8 | -8.8 | 131 | -18.5 | -18.9 | -18.0 | wait | 8 of the 10 nights a verdict needs | 0.5 |

### b. The gap's side at the last read, by |gap|

| |gap| points | lines | nights | won % | price % | won − price pp | low | high | ROI after tax % |
|---|---|---|---|---|---|---|---|---|
| [0, 3) | 213 | 8 | 50.7 | 49.9 | 0.8 | -3.8 | 4.8 | -16.9 |
| [3, 6) | 273 | 8 | 50.5 | 50.2 | 0.4 | -3.8 | 3.8 | -17.7 |
| [6, 10) | 168 | 7 | 52.4 | 49.9 | 2.5 | -0.7 | 7.2 | -14.0 |
| [10, 15) | 105 | 8 | 46.7 | 50.1 | -3.5 | -11.8 | 2.4 | -23.7 |
| [15, 1000) | 24 | 2 | 41.7 | 49.9 | -8.2 | -29.2 | -2.7 | -31.4 |

Per team at its last read:

| teams | nights | mean gap | sd gap | corr(gap, players − lines) | corr(gap, team − T) |
|---|---|---|---|---|---|
| 122 | 8 | 3.091 | 6.792 | -0.071 | 0.021 |

## Recognition (nights up to 2026-11-20): describes

### a. The signal (after tax)

| nights | signals | not takeable | unchecked | settled | won % | ROI after tax % | ROI low | ROI high | with a close | CLV after tax % | CLV low | CLV high | verdict | why | won − price pp |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 31 | 1484 | 137 | 523 | 1428 | 51.5 | -16.3 | -19.7 | -11.9 | 402 | -18.5 | -19.1 | -17.9 | rejected | the high end of the 99% range of the CLV is below 0 | 1.2 |

### b. The gap's side at the last read, by |gap|

| |gap| points | lines | nights | won % | price % | won − price pp | low | high | ROI after tax % |
|---|---|---|---|---|---|---|---|---|
| [0, 3) | 761 | 29 | 50.5 | 50.1 | 0.4 | -2.4 | 3.2 | -17.7 |
| [3, 6) | 614 | 29 | 51.6 | 50.1 | 1.5 | -2.1 | 5.0 | -15.6 |
| [6, 10) | 656 | 30 | 50.8 | 49.9 | 0.9 | -2.6 | 4.4 | -16.7 |
| [10, 15) | 475 | 27 | 48.0 | 50.1 | -2.1 | -5.9 | 2.6 | -21.5 |
| [15, 1000) | 505 | 22 | 48.9 | 50.0 | -1.1 | -5.9 | 3.7 | -19.9 |

Per team at its last read:

| teams | nights | mean gap | sd gap | corr(gap, players − lines) | corr(gap, team − T) |
|---|---|---|---|---|---|
| 468 | 31 | -0.682 | 15.203 | 0.041 | 0.022 |

## c. As a model input (recognition nights, the later 30% scored)

| model | scored lines | vs market | low | high | shift coefficient |
|---|---|---|---|---|---|
| market + Over/Under bias | 1017 | 0.0013 | -0.0001 | 0.0027 | – |
| + the team-total shift | 1017 | 0.0020 | 0.0002 | 0.0042 | -0.1255 |
