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
backtest/reason_lift.py; a hypothesis whose definition changed gets its own D in D_OF, and its test starts again). Writes data/backtest/time_patterns.md and .json. The statuses in
mispricing_status.json are set by hand.

## Evaluation (nights after 2026-11-30 (H11: 2026-12-05, a new D after a definition change)): decides

### a. Does the signal pay (after tax)

| hypothesis | nights | signals | not takeable | unchecked | settled | won % | ROI after tax % | ROI low | ROI high | with a close | CLV after tax % | CLV low | CLV high | verdict | why |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H11 = P1, line chasing | 0 | 0 | 0 | 0 | 0 | – | – | – | – | 0 | – | – | – | wait | 0 of the 10 nights a verdict needs |
| H7 = P3a, early lines | 4 | 2 | 1 | 0 | 2 | 100.0 | 48.3 | 44.3 | 52.2 | 0 | – | – | – | wait | 4 of the 10 nights a verdict needs |
| H8 = P3b, a move with no news | 4 | 522 | 337 | 126 | 507 | 53.5 | -17.8 | -21.1 | -17.3 | 148 | -19.4 | -19.6 | -17.0 | wait | 4 of the 10 nights a verdict needs |

### b. The side against its price at the signal's read (settled)

| hypothesis | settled | nights | won % | price % | won − price pp | low | high | moved | toward us % |
|---|---|---|---|---|---|---|---|---|---|
| H11 = P1, line chasing | 0 | 0 | – | – | – | – | – | – | – |
| H7 = P3a, early lines | 2 | 2 | 100.0 | 55.0 | 45.0 | 43.3 | 46.8 | 3.0 | 66.7 |
| H8 = P3b, a move with no news | 965 | 4 | 51.9 | 52.6 | -0.7 | -2.5 | 3.0 | – | – |

## Recognition (nights up to 2026-11-30 (H11: 2026-12-05, a new D after a definition change)): description only

### a. Does the signal pay (after tax)

| hypothesis | nights | signals | not takeable | unchecked | settled | won % | ROI after tax % | ROI low | ROI high | with a close | CLV after tax % | CLV low | CLV high | the rule on these nights (no verdict) | because |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H11 = P1, line chasing | 44 | 231 | 124 | 17 | 213 | 53.1 | -22.2 | -33.8 | -12.2 | 80 | -20.2 | -21.3 | -19.0 | rejected | the high end of the 99% range of the CLV is below 0 |
| H7 = P3a, early lines | 40 | 8 | 3 | 1 | 7 | 57.1 | -12.3 | -76.1 | 68.1 | 2 | -21.8 | – | – | wait | neither range is clear of 0 yet |
| H8 = P3b, a move with no news | 40 | 5449 | 3476 | 673 | 5245 | 54.0 | -17.0 | -19.8 | -14.1 | 1815 | -20.0 | -20.3 | -19.6 | rejected | the high end of the 99% range of the CLV is below 0 |

### b. The side against its price at the signal's read (settled)

| hypothesis | settled | nights | won % | price % | won − price pp | low | high | moved | toward us % |
|---|---|---|---|---|---|---|---|---|---|
| H11 = P1, line chasing | 343 | 33 | 57.1 | 55.4 | 1.7 | -4.5 | 8.1 | – | – |
| H7 = P3a, early lines | 11 | 7 | 54.5 | 54.0 | 0.6 | -32.0 | 46.2 | 10.0 | 60.0 |
| H8 = P3b, a move with no news | 9166 | 25 | 53.5 | 52.8 | 0.7 | -0.4 | 1.8 | – | – |
