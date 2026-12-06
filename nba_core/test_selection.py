"""The one selection pipeline of dashboard v3 on frozen slates (tests/v3_slates.py)."""
import pandas as pd
import pytest

from nba_core import selection as sel
from tests import v3_slates as slates


def _run(scenario):
    priced, ctx = scenario()
    state_args = {'calibrated': ctx.get('calibrated', True)}
    out = sel.select(priced, **ctx)
    return out, sel.slate_state(out, ctx['now'], **state_args)


def _by_player(out, player_id, bet_type='PTS'):
    return out[(out['player_id'] == player_id) & (out['bet_type'] == bet_type)].iloc[0]


def test_the_usual_night_is_a_complete_screening_with_no_bet():
    out, state = _run(slates.complete_no_bet)
    assert state['coverage'] == sel.COMPLETE and state['qualifying'] == 0
    assert state['games'] == 2 and state['evaluated'] == 2
    watch = sel.tier(out, sel.WATCHLIST)
    assert list(watch['team']) == ['bos', 'gs', 'ny', 'lal']                   # closest to break-even first
    assert list(watch['rank']) == [1, 2, 3, 4]
    assert watch['distance_pp'].is_monotonic_increasing
    assert (watch['distance_pp'] > 0).all()


def test_one_prop_per_team_in_every_tier():
    for scenario in (slates.complete_no_bet, slates.with_qualifying, slates.two_props_one_team,
                     slates.one_player_two_lines, slates.partial):
        out, _ = _run(scenario)
        picked = out[out['tier'] != sel.REJECTED]
        assert not picked['team'].duplicated().any(), scenario.__name__


def test_a_qualifying_line_takes_its_teams_place_and_is_ranked_by_expected_return():
    out, state = _run(slates.with_qualifying)
    good = sel.tier(out, sel.QUALIFIES)
    assert list(good['player_id']) == [11] and good['rank'].iloc[0] == 1
    assert good['ev_net_100'].iloc[0] > 0
    assert state['qualifying'] == 1
    other = _by_player(out, 12)
    assert other['rejection'] == sel.TEAM_SELECTION and other['rejection_values']['kept_name'] == 'Player 11'
    assert 'bos' not in set(sel.tier(out, sel.WATCHLIST)['team'])


def test_without_an_admitted_threshold_a_positive_line_stays_on_the_watchlist():
    priced, ctx = slates.with_qualifying()
    ctx = {k: v for k, v in ctx.items() if k != 'threshold'}            # decisions.ADMITTED_THRESHOLD is None
    out = sel.select(priced, **ctx)
    row = _by_player(out, 11)
    assert row['tier'] == sel.WATCHLIST and row['ev_positive'] and not row['qualifies']
    assert sel.tier(out, sel.QUALIFIES).empty


def test_the_team_keeps_the_line_closest_to_break_even():
    out, _ = _run(slates.two_props_one_team)
    assert _by_player(out, 12, 'AST')['tier'] == sel.WATCHLIST
    assert _by_player(out, 11)['rejection'] == sel.TEAM_SELECTION


def test_a_player_keeps_his_line_with_the_highest_expected_return():
    out, _ = _run(slates.one_player_two_lines)
    assert _by_player(out, 11, 'REB')['tier'] == sel.WATCHLIST
    dup = _by_player(out, 11)
    assert dup['rejection'] == sel.DUPLICATE and dup['rejection_values']['kept'] == 'REB'


def test_a_push_lowers_break_even_and_is_carried_through():
    out, _ = _run(slates.push_line)
    whole, half = _by_player(out, 11), _by_player(out, 21)
    assert whole['p_push'] == pytest.approx(0.07)
    assert whole['p_win'] + whole['p_push'] + whole['p_lose'] == pytest.approx(1.0)
    assert whole['break_even_pct'] < half['break_even_pct']


def test_a_missing_lineup_and_a_questionable_player_are_lineup_rejections_and_the_slate_is_partial():
    out, state = _run(slates.partial)
    assert _by_player(out, 21)['rejection'] == sel.LINEUP
    assert _by_player(out, 21)['rejection_values']['why'] == 'may_not_play'
    assert _by_player(out, 31)['rejection_values'] == {'why': 'no_lineup', 'team': 'GS'}
    assert _by_player(out, 22)['tier'] == sel.WATCHLIST                       # NY's other player is still picked
    assert state['coverage'] == sel.PARTIAL and state['evaluated'] == 1 and list(state['waiting']) == [2]


def test_stale_odds_leave_nothing_to_evaluate():
    out, state = _run(slates.stale_odds)
    assert (out['rejection'] == sel.STALE_ODDS).all()
    assert out['rejection_values'].iloc[0]['minutes'] == 240
    assert state['coverage'] == sel.NONE


def test_without_a_calibration_the_slate_cannot_be_evaluated():
    out, state = _run(slates.unavailable)
    assert (out['rejection'] == sel.DATA_QUALITY).all()
    assert state['coverage'] == sel.NONE and state['missing'] == ['calibration']


def test_started_games_drop_out_and_the_rest_is_complete():
    out, state = _run(slates.started)
    assert set(out.loc[out['rejection'] == sel.GAME_STARTED, 'event_id']) == {1}
    assert state['games'] == 1 and state['coverage'] == sel.COMPLETE


def test_a_red_flag_is_a_data_quality_rejection():
    priced, ctx = slates.complete_no_bet()
    priced.loc[0, 'red flag'] = 'only 2 games this season'
    out = sel.select(priced, **ctx)
    assert out.loc[0, 'rejection'] == sel.DATA_QUALITY
    assert out.loc[0, 'rejection_values']['flag'] == 'only 2 games this season'


def test_every_line_has_a_tier_and_rejections_are_counted_in_pipeline_order():
    out, state = _run(slates.partial)
    assert set(out['tier']) <= {sel.QUALIFIES, sel.WATCHLIST, sel.REJECTED}
    assert ((out['tier'] == sel.REJECTED) == out['rejection'].notna()).all()
    assert list(state['rejected']) == list(sel.REJECTIONS)
    assert sum(state['rejected'].values()) + state['qualifying'] + state['watchlist'] == len(out)


def test_ranking_uses_unrounded_numbers():
    # two teams 1e-7 pp apart print the same, yet the closer one (NY, later in the stable order) ranks first
    priced = pd.DataFrame([slates.line(11, 'bos', 1, p_win=0.53), slates.line(21, 'ny', 1, p_win=0.53 + 1e-9)])
    out = sel.select(priced, now=slates.NOW, odds_fetched_at=slates.FETCHED,
                     lineups=slates.lineups(('bos', 'ny')))
    assert list(sel.tier(out, sel.WATCHLIST)['team']) == ['ny', 'bos']


def test_market_id_does_not_depend_on_line_or_odds():
    a = slates.line(11, 'bos', 1, line_=20.5, odds=1.85)
    b = slates.line(11, 'bos', 1, line_=21.5, odds=1.95)
    assert sel.market_id(a) == sel.market_id(b) == 'P:1:11:PTS'


def test_empty_input():
    out = sel.select(pd.DataFrame(), now=slates.NOW)
    assert out.empty and 'tier' in out
    assert sel.slate_state(out, slates.NOW)['coverage'] == sel.NONE


def test_analysis_mode_never_qualifies():
    from nba_core.pricing_contract import ANALYSIS_PROFILE
    priced, ctx = slates.with_qualifying()
    out = sel.select(priced, **ctx, profile=ANALYSIS_PROFILE)
    assert not out['qualifies'].any() and sel.QUALIFIES not in set(out['tier'])
    assert (out['tier'] == sel.WATCHLIST).sum() == 4             # one per team, as ever
