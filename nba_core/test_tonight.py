"""evaluate_tonight: one result with candidates, records, state and sources."""
import pandas as pd

from models import FITTED
from nba_core import selection as sel
from nba_core.tonight import evaluate_tonight
from tests import v3_slates as slates


def _run(scenario, **kw):
    priced, ctx = scenario()
    return evaluate_tonight(priced, ctx['now'], odds_fetched_at=ctx['odds_fetched_at'], lineups=ctx['lineups'],
                            lineup_fetched_at=slates.FETCHED, calibration_status=FITTED if ctx['calibrated'] else None,
                            stats_through='2026-10-21', versions={'model_version': 'm1', 'calibration_id': 'c1'},
                            **kw)


def test_the_records_follow_the_candidates_one_to_one():
    out = _run(slates.complete_no_bet)
    assert len(out['records']) == len(out['candidates'])
    assert list(out['records']['market_id']) == list(out['candidates']['market_id'])
    assert out['state']['coverage'] == sel.COMPLETE
    assert out['sources']['odds']['level'] == 'ok' and out['sources']['model']['level'] == 'ok'


def test_without_a_calibration_nothing_is_evaluated():
    out = _run(slates.unavailable)
    assert out['state']['coverage'] == sel.NONE and out['state']['missing'] == ['calibration']


def test_no_fetch_means_no_evaluation():
    out = evaluate_tonight(pd.DataFrame(), slates.NOW)
    assert out['state']['coverage'] == sel.NONE and out['records'].empty


def test_only_the_next_night_still_to_play_is_evaluated():
    from nba_core.tonight import next_night
    priced, _ = slates.complete_no_bet()
    tomorrow = priced.assign(event_id=priced['event_id'] + 10, start_time='2026-10-23T23:30:00Z')
    both = pd.concat([priced, tomorrow], ignore_index=True)
    assert set(next_night(both, slates.NOW)['event_id']) == {1, 2}
    # once tonight's games have all started, tomorrow is next
    late = pd.Timestamp('2026-10-23T03:00:00Z')
    assert set(next_night(both, late)['event_id']) == {11, 12}


def test_stats_days_behind_mean_tonight_cant_be_judged():
    priced, ctx = slates.complete_no_bet()
    out = evaluate_tonight(priced, ctx['now'], odds_fetched_at=ctx['odds_fetched_at'], lineups=ctx['lineups'],
                           lineup_fetched_at=slates.FETCHED, calibration_status=FITTED, stats_through='2026-10-18',
                           versions={'model_version': 'm1', 'calibration_id': 'c1'})
    assert out['state']['coverage'] == sel.NONE and out['state']['missing'] == ['stats']


def test_a_fetch_with_no_lines_for_the_slate_is_a_fetch_not_missing_odds():
    # 7.12: the computer slept, Superbet had been fetched but no lines were saved for the slate yet; Tonight said
    # "no current Superbet odds" and "no calibration" while Data & system said odds 17 h old, calibration fitted
    out = evaluate_tonight(pd.DataFrame(), slates.NOW, odds_fetched_at=slates.FETCHED, calibration_status=FITTED,
                           stats_through='2026-10-21')
    assert out['state']['coverage'] == sel.NONE and out['state']['missing'] == ['lines']
    assert out['sources']['odds']['level'] != 'missing'


def test_without_any_fetch_the_odds_are_missing():
    out = evaluate_tonight(pd.DataFrame(), slates.NOW, calibration_status=FITTED, stats_through='2026-10-21')
    assert out['state']['missing'] == ['odds']
