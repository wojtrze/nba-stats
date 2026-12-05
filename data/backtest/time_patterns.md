# Time patterns H11, H7, H8

Every Superbet offer saved before tip-off (news.offers: the schedule's reads rebuilt from the quote changes, older
games from the dashboard's snapshots); our model's numbers from the live-recorded snapshots (superbet_props,
prediction_origin 'recorded_live'); RotoWire's versions as saved before each read.

  a. Does the signal pay (decides): every pattern's side, no threshold of its own, counted and judged exactly as
     backtest/mispricing_eval's signals: once per game, player, bet and side at its first read where it could be
     taken (the next read still had the same line and odds not worse), after-tax CLV and ROI with 99% ranges from
     resampling whole nights, the registry's verdict.
  b. The mechanism (descriptive): at the signal's read, how often its side won against its margin-free price (all
     signals settled, taken or not); for H7 also the share of lines Superbet moved toward our side by the close.

Nights up to D are recognition (description only); nights after D decide, at least 10 (D as in
backtest/reason_lift.py). Writes data/backtest/time_patterns.md and .json. The statuses in
mispricing_status.json are set by hand.

## Evaluation (nights after 2026-11-30): decides

### a. Does the signal pay (after tax)

| hypothesis | nights | signals | not takeable | unchecked | settled | won % | ROI after tax % | ROI low | ROI high | with a close | CLV after tax % | CLV low | CLV high | verdict | why |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H11 = P1, line chasing | 0 | 0 | 0 | 0 | 0 | – | – | – | – | 0 | – | – | – | wait | 0 of the 10 nights a verdict needs |
| H7 = P3a, early lines | 0 | 0 | 0 | 0 | 0 | – | – | – | – | 0 | – | – | – | wait | 0 of the 10 nights a verdict needs |
| H8 = P3b, a move with no news | 0 | 0 | 0 | 0 | 0 | – | – | – | – | 0 | – | – | – | wait | 0 of the 10 nights a verdict needs |

### b. The side against its price at the signal's read (settled)

| hypothesis | settled | nights | won % | price % | won − price pp | low | high |
|---|---|---|---|---|---|---|---|
| H11 = P1, line chasing | 0 | 0 | – | – | – | – | – |
| H7 = P3a, early lines | 0 | 0 | – | – | – | – | – |
| H8 = P3b, a move with no news | 0 | 0 | – | – | – | – | – |

## Recognition (nights up to 2026-11-30): description only

### a. Does the signal pay (after tax)

| hypothesis | nights | signals | not takeable | unchecked | settled | won % | ROI after tax % | ROI low | ROI high | with a close | CLV after tax % | CLV low | CLV high | the rule on these nights (no verdict) | because |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H11 = P1, line chasing | 39 | 213 | 105 | 17 | 198 | 54.0 | -20.5 | -33.2 | -8.8 | 81 | -20.1 | -21.2 | -18.9 | rejected | the high end of the 99% range of the CLV is below 0 |
| H7 = P3a, early lines | 39 | 8 | 3 | 1 | 7 | 57.1 | -12.3 | -76.1 | 68.1 | 2 | -21.8 | – | – | wait | neither range is clear of 0 yet |
| H8 = P3b, a move with no news | 39 | 5188 | 3294 | 601 | 5003 | 53.9 | -17.0 | -20.0 | -13.6 | 1815 | -20.0 | -20.3 | -19.6 | rejected | the high end of the 99% range of the CLV is below 0 |

### b. The side against its price at the signal's read (settled)

| hypothesis | settled | nights | won % | price % | won − price pp | low | high | moved | toward us % |
|---|---|---|---|---|---|---|---|---|---|
| H11 = P1, line chasing | 312 | 27 | 56.1 | 55.2 | 0.9 | -6.2 | 7.6 | – | – |
| H7 = P3a, early lines | 11 | 7 | 54.5 | 54.0 | 0.6 | -32.0 | 46.2 | 10.0 | 60.0 |
| H8 = P3b, a move with no news | 8695 | 24 | 53.5 | 52.8 | 0.7 | -0.2 | 1.8 | – | – |
