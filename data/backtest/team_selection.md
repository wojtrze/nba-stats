# One prop per team: dashboard v3's selection on past Superbet nights

Every saved Superbet line priced by the current model is judged by its last fetch before tip-off and settled. Nights
are split in time order: development (the first 50%), validation (the next 25%) and test (the last 25%). The
calibration that turns the model's raw chances into p_win is fitted walk-forward: on development for the validation
nights, on development + validation for the test nights, never on the nights it scores. Development itself is
scored with its own fit and is labelled in-sample.

Each night goes through the same select() the dashboard runs: a player's best line, then one prop per team; a
team's pick qualifies only with a positive expected return after tax that clears decisions.ADMITTED_THRESHOLD, else
it is the team's watchlist line (closest to break-even). The historical lines carry no tip-off clock, odds age or
RotoWire role, so only the price, red flag (the saved 🔴), duplicate and team gates apply here.

What is fixed in advance, not chosen from these numbers: the ranking keys (expected return for qualifying lines,
distance to break-even for the watchlist) follow from the objective, a positive expected return after the 12% tax,
and a rule is never picked for its hit rate. The one gate setting compared (red flag on / off) is compared on
validation only; the frozen setting (FROZEN) is the dashboard's: a red flag removes the line.

Written to data/backtest/team_selection.md; the test period's run is recorded in team_selection_test.json.

Periods: development 2026-10-20 – 2026-11-11 (22 nights); validation 2026-11-12 – 2026-11-22 (11 nights); test 2026-11-23 – 2026-12-05 (12 nights).
Admitted threshold: none admitted (decisions.ADMITTED_THRESHOLD is None), so nothing can qualify.

Hit rate leaves pushes out; realised win rate counts them as not won, comparable to p_win. ROI is per 100 PLN paid after the 12% tax, with its 95% range from resampling whole nights.

| period | group | bets | nights | nights with no qualifying % | hit rate % (pushes out) | realised win rate % | mean predicted p_win % | price said % | mean EV per 100 | net ROI after tax % | ROI 95% low | ROI 95% high |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| development (in-sample) | qualifies | 0 | 0 | 100.0 | – | – | – | – | – | – | – | – |
| development (in-sample) | watchlist (team picks) | 339 | 22 | 100.0 | 56.0 | 56.0 | 56.9 | 52.6 | -12.0 | -13.2 | -20.9 | -4.7 |
| development (in-sample) | watchlist with EV > 0 | 0 | 0 | 100.0 | – | – | – | – | – | – | – | – |
| development (in-sample) | every priced line (its EV side) | 31236 | 22 | 100.0 | 54.3 | 54.3 | 54.4 | 52.6 | -16.2 | -16.2 | -17.6 | -15.0 |
| validation | qualifies | 0 | 0 | 100.0 | – | – | – | – | – | – | – | – |
| validation | watchlist (team picks) | 156 | 11 | 100.0 | 59.6 | 59.6 | 57.9 | 53.3 | -11.6 | -8.8 | -18.4 | 0.9 |
| validation | watchlist with EV > 0 | 0 | 0 | 100.0 | – | – | – | – | – | – | – | – |
| validation | every priced line (its EV side) | 14987 | 11 | 100.0 | 54.0 | 54.0 | 54.5 | 52.7 | -16.2 | -16.8 | -19.0 | -14.9 |
| test | qualifies | 0 | 0 | 100.0 | – | – | – | – | – | – | – | – |
| test | watchlist (team picks) | 162 | 12 | 100.0 | 56.8 | 56.8 | 56.5 | 52.4 | -12.4 | -12.3 | -25.2 | -0.2 |
| test | watchlist with EV > 0 | 0 | 0 | 100.0 | – | – | – | – | – | – | – | – |
| test | every priced line (its EV side) | 15137 | 12 | 100.0 | 54.1 | 54.1 | 54.2 | 52.7 | -16.6 | -16.8 | -18.1 | -15.2 |

## Red flag gate, validation only (watchlist picks)

| red flag gate | bets | nights | hit rate % (pushes out) | realised win rate % | mean predicted p_win % | price said % | mean EV per 100 | net ROI after tax % | ROI 95% low | ROI 95% high |
|---|---|---|---|---|---|---|---|---|---|---|
| on (frozen) | 156 | 11 | 59.6 | 59.6 | 57.9 | 53.3 | -11.6 | -8.8 | -18.4 | 0.9 |
| off | 156 | 11 | 59.6 | 59.6 | 57.9 | 53.1 | -11.4 | -8.5 | -18.3 | 1.0 |
