"""The experiment's frozen configuration. Every number that shapes the cohort, the models, the test split, the
selection or the verdict is here, fixed before the final test block is read; a change is a new version (v2...), with
its own output folder, never an edit of v1.

Timing (decided 2026-12-05): a scheduled slot's fetched_at is stamped when the slot STARTS; Superbet is read after
RotoWire within superbet_fetcher.RUN_DEADLINE (240 s). A read therefore counts as available only at
fetched_at + read_allowance_min, and the decision is taken at tip − horizon_min + read_allowance_min, so the read of
the T−60 slot is the latest one a decision may use. Every other input (RotoWire, stats) is cut at the same moment.

Two disclosed changes made after a first development run on 2026-12-05, before the outputs were committed:

1. The final test was exactly the last 8 nights, which made the block grid depend on how many nights exist (a night
   added later moved earlier blocks and so changed earlier predictions). The grid is now anchored at the first
   night and the final test is the last whole blocks covering at least that many nights. No threshold changed.
   That first run was also `inconclusive` (281 settled lines and 22 picks per model in the primary band), and its
   point estimate had the other sign: B3 − B2 log loss −0.0030 [−0.0147, +0.0062] then, +0.0036 [−0.0092,
   +0.0130] with the anchored grid (before change 2); both ranges include 0.
2. A read counts as available at fetched_at + read_allowance_min, or later when data/run_log.csv says the run that
   started at that stamp took longer (a run the computer slept through: on 4.12 a T-60 slot logged 15.5 h, so its
   reads may have come after tip-off). This applies the timing decision above to runs that broke its assumption;
   it was not chosen by looking at results.
"""
import hashlib
import json
from typing import Dict

CONFIG_V1: Dict = {
    'version': 'v1',
    'bookmaker': 'superbet',
    'season': 2026,
    'season_type': 'regular',
    'market': 'PTS',
    'horizon': 'T-60',
    # --- timing ---
    'horizon_min': 60,                    # the decision horizon: the T-60 slot
    'read_allowance_min': 5,              # a read is available at fetched_at + this (RUN_DEADLINE 4 min + RotoWire)
    'max_confirmation_age_min': 20,       # decision_at − fetched_at of the confirming read, at most
    # --- features ---
    'exposure_min_den': 3,                # fewer qualifying earlier games: exposure unavailable (never 0)
    'out_play_pct': 0,                    # RotoWire play_pct at or below this = out (not in the player pool)
    # --- models ---
    'ridge_lambda': 2.0,                  # L2 penalty on B3's new terms only (intercept and market slope free)
    'winsor': [0.01, 0.99],               # last_game_surprise clipped at the training block's percentiles
    # --- walk-forward on whole NBA nights ---
    'warmup_nights': 10,                  # first settled nights: training only
    'block_nights': 3,                    # nights per walk-forward block
    'final_test_min_nights': 8,           # final test: the last blocks covering ≥ max(this, ceil(share × nights))
    'final_test_share': 0.30,
    # --- selection: at most one pick per game, each odds band a scenario of its own ---
    'odds_bands': [[1.70, 1.85], [1.85, 2.00], [2.00, 2.30]],    # [low, high): the last one includes its high
    'primary_band': [1.85, 2.00],         # the band the verdict is read on
    'cost_profile': 'superbet_standard',
    # --- uncertainty and verdict ---
    'bootstrap_draws': 2000,
    'seed': 20261205,
    'min_log_loss_gain': 0.002,           # per line: smallest improvement that matters
    'min_hit_gain_pp': 3.0,               # hit rate, percentage points
    'min_final_nights': 8,
    'min_final_lines': 300,               # settled lines every model priced in the final block (all cohort lines,
                                          # not only the ones with both features)
    'min_final_picks': 50,                # settled picks in the primary band in the final block
}

# v2 (2026-12-05, after the code review of PR #44): the same model, thresholds and selection; four rules of the
# cohort and the split corrected, each applying the T-60 timing decision more faithfully, none chosen from results.
CONFIG_V2: Dict = CONFIG_V1 | {
    'version': 'v2',
    # the T-60 slot starts when the loop gets to it, a few seconds after tip − 60: a read stamped within this
    # after tip − horizon (and available by nominal decision + this) moves the event's decision to the moment it
    # became available, and every input is cut there (v1: such a read was dropped, the game usually went stale)
    'slot_tolerance_min': 2,
    # run_log rows matched to a read's stamp within this many seconds (v1: exactly)
    'log_match_s': 5,
    # a scheduled read (quote stream) without any run_log row is never available (v1: stamp + allowance)
    'require_logged_reads': True,
    # a trailing block shorter than block_nights is scored only once whole (v1: scored as it was)
    'complete_blocks_only': True,
}
# every config also leaves out events whose Superbet tip-off time changed between reads (start_time_changed; none
# had by Dec 5, so v1's outputs are unaffected)

CONFIGS = {'v1': CONFIG_V1, 'v2': CONFIG_V2}
DEFAULT = 'v2'


def config_hash(config: Dict) -> str:
    """A short fingerprint of a configuration (sorted JSON), printed in the report."""
    return hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:12]
