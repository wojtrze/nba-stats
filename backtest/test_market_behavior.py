"""backtest.market_behavior: the cohort sees only what was there by each decision, the features and predictions
don't move when the future changes, selection takes at most one pick per game without looking at results, and the
experiment never touches production files.

A small synthetic world: BOS hosts NY every night from Nov 2 2026 (tip 23:30 UTC = 19:30 ET), two players a team;
Superbet is read at T−90 and T−60 (the quote stream and a priced snapshot at T−60), RotoWire saved at T−120.
"""
import hashlib
import os

import numpy as np
import pandas as pd
import pytest

import backtest  # noqa: F401
from backtest.market_behavior import cohort, evaluate, features, models, selection
from backtest.market_behavior.config import CONFIG_V2
from backtest.market_behavior.run import finish, run, write

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = CONFIG_V2 | {'warmup_nights': 3, 'block_nights': 2, 'final_test_min_nights': 2, 'final_test_share': 0.2,
                   'bootstrap_draws': 200, 'odds_bands': [[1.70, 2.00], [2.00, 2.30]], 'primary_band': [1.70, 2.00]}
PLAYERS = {7: ('A Player', 'ny', 20), 8: ('B Player', 'ny', 12), 9: ('C Player', 'bos', 18),
           10: ('D Player', 'bos', 10)}
FIRST = pd.Timestamp('2026-11-02')


def _stamp(t: pd.Timestamp) -> str:
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


def _tip(i: int) -> pd.Timestamp:
    return pd.Timestamp(FIRST + pd.Timedelta(days=i), tz='UTC') + pd.Timedelta(hours=23, minutes=30)


def _pts(pid: int, i: int) -> int:
    return PLAYERS[pid][2] + (i * pid) % 7 - 3


def _logs(nights: int, early: int = 5) -> pd.DataFrame:
    """Prepared game logs: `early` nights before the Superbet ones (Oct 26–30), then one game a night."""
    from models import prepare_logs
    rows = []
    days = [pd.Timestamp('2026-10-26') + pd.Timedelta(days=k) for k in range(early)] + \
           [FIRST + pd.Timedelta(days=i) for i in range(nights)]
    for k, day in enumerate(days):
        i = k - early
        for pid, (name, team, _) in PLAYERS.items():
            pts = _pts(pid, i)
            home = team == 'bos'
            rows.append({'OPP': 'NY' if home else 'BOS', 'Result': 'W100-90', 'MIN': 30.0 + (k * pid) % 5,
                         'FG%': 50.0, '3P%': 35.0, 'FT%': 80.0, 'REB': 5, 'AST': 3, 'BLK': 1, 'STL': 1, 'PF': 2,
                         'TO': 2, 'PTS': pts, 'FGM': pts // 2, 'FGA': pts // 2 + 6, '3PM': 1, '3PA': 4, 'FTM': 2,
                         'FTA': 3, 'type': 'home' if home else 'away', 'Date': day.strftime('%Y-%m-%d'),
                         'season_id': 2026, 'player_id_ESPN': pid, 'player_name_ESPN': name.replace(' ', ''),
                         'team': team, 'game_id': f'g{k}', 'season_type': 'regular', 'starter': True,
                         'position': 'G', 'OREB': 1, 'DREB': 4, 'PLUS_MINUS': 0, 'player_display_name': name})
    return prepare_logs(pd.DataFrame(rows))


def _games(logs: pd.DataFrame) -> pd.DataFrame:
    g = logs.groupby(['game_id', 'Date', 'type'])['PTS'].sum().unstack().reset_index()
    out = pd.DataFrame({'game_id': g['game_id'], 'date': pd.to_datetime(g['Date']), 'season_id': 2026,
                        'season_type': 'regular', 'home': 'bos', 'away': 'ny', 'home_score': g['home'],
                        'away_score': g['away']})
    box = {'FGM': 40, 'FGA': 88, '3PM': 12, '3PA': 35, 'FTM': 15, 'FTA': 20, 'OREB': 10, 'DREB': 34, 'REB': 44,
           'AST': 25, 'STL': 8, 'BLK': 5, 'TO': 13, 'PF': 19}
    return out.assign(**{f'{side}_{k}': v for side in ('home', 'away') for k, v in box.items()})


def world(nights: int = 10) -> dict:
    """inputs in load_inputs' shape. Odds differ by player so every model has a preference."""
    props, quotes, fetches, rotowire = [], [], [], []
    for i in range(nights):
        tip, event = _tip(i), 1000 + i
        for minutes in (90, 60):
            at = _stamp(tip - pd.Timedelta(minutes=minutes))
            fetches.append({'fetched_at': at, 'event_id': event, 'start_time': _stamp(tip), 'n_props': 4,
                            'n_game_odds': 0, 'run_kind': f'T-{minutes}'})
            for pid, (name, team, base) in PLAYERS.items():
                over = round(1.80 + 0.03 * ((pid + i) % 5), 2)
                under = round(3.7 - over, 2)
                row = {'fetched_at': at, 'event_id': event, 'name_ESPN': name.replace(' ', ''), 'bet_type': 'PTS',
                       'line': base + 0.5, 'over_odds': over, 'under_odds': under}
                if minutes == 90:
                    quotes.append(row)
                else:
                    props.append(row | {'name': name, 'home': 'bos', 'away': 'ny', 'start_time': _stamp(tip),
                                        'model_version': None, 'prediction_origin': None, 'raw_over_pct': np.nan})
        for pid, (name, team, _) in PLAYERS.items():
            rotowire.append({'fetched_at': _stamp(tip - pd.Timedelta(minutes=120)),
                             'game_date': (FIRST + pd.Timedelta(days=i)).strftime('%Y-%m-%d'), 'tip_et': '7:30 PM ET',
                             'away': 'ny', 'home': 'bos', 'team': team, 'side': 'home' if team == 'bos' else 'away',
                             'lineup_status': 'expected', 'role': 'starter', 'pos': 'G', 'name': name,
                             'rotowire_id': pid, 'play_pct': 100, 'injury': None})
    logs = _logs(nights)
    fetches = pd.DataFrame(fetches)
    run_log = pd.DataFrame({'started_at': fetches['fetched_at'].unique(), 'job': 'quotes', 'command': 'scheduled',
                            'exit_code': 0, 'seconds': 55.0, 'summary': ''})
    return {'props': pd.DataFrame(props), 'quotes': pd.DataFrame(quotes), 'event_fetches': fetches,
            'rotowire': pd.DataFrame(rotowire), 'replay': pd.DataFrame(), 'logs': logs, 'games': _games(logs),
            'run_log': run_log, 'b1_sources': None, 'b1_unavailable': 'not in the synthetic world'}


def _build(w: dict) -> dict:
    return cohort.build(w['props'], w['quotes'], w['event_fetches'], w['logs'], w['games'], CFG, w['run_log'])


def _rec(out: dict, event: int, name: str = 'APlayer') -> pd.Series:
    r = out['records']
    return r[(r['event_id'] == event) & (r['name_ESPN'] == name)].iloc[0]


def _quote(i: int, minutes: float, name='APlayer', **kw) -> dict:
    tip = _tip(i)
    return {'fetched_at': _stamp(tip - pd.Timedelta(minutes=minutes)), 'event_id': 1000 + i, 'name_ESPN': name,
            'bet_type': 'PTS', 'line': 20.5, 'over_odds': 1.9, 'under_odds': 1.9} | kw


def _read(i: int, minutes: float) -> dict:
    tip = _tip(i)
    return {'fetched_at': _stamp(tip - pd.Timedelta(minutes=minutes)), 'event_id': 1000 + i,
            'start_time': _stamp(tip), 'n_props': 4, 'n_game_odds': 0, 'run_kind': 'test'}


def _add(w: dict, quotes=(), reads=()) -> dict:
    w = dict(w)
    w['quotes'] = pd.concat([w['quotes'], pd.DataFrame(list(quotes))], ignore_index=True) if quotes else w['quotes']
    w['event_fetches'] = pd.concat([w['event_fetches'], pd.DataFrame(list(reads))], ignore_index=True) \
        if reads else w['event_fetches']
    if reads:
        logged = pd.DataFrame([{'started_at': r['fetched_at'], 'job': 'quotes', 'command': 'test', 'exit_code': 0,
                                'seconds': 55.0, 'summary': ''} for r in reads])
        w['run_log'] = pd.concat([w['run_log'], logged], ignore_index=True)
    return w


# --- the decision moment ---

def test_the_t60_read_decides_and_a_read_finishing_after_the_decision_doesnt():
    w = world(3)
    base = _rec(_build(w), 1001)
    assert base['exclusion_reason'] is None
    assert base['confirmed_at'] == _tip(1) - pd.Timedelta(minutes=60)
    assert base['decision_at'] == _tip(1) - pd.Timedelta(minutes=55)
    # a read stamped 2 min after T-60 counts only at T-53: after the decision, so it changes nothing
    later = _add(w, [_quote(1, 58, over_odds=2.6, under_odds=1.45)], [_read(1, 58)])
    after = _rec(_build(later), 1001)
    assert (after['over_odds'], after['under_odds'], after['confirmed_at']) == \
           (base['over_odds'], base['under_odds'], base['confirmed_at'])
    # one stamped at T-61 does (available at T-56)
    earlier = _add(w, [_quote(1, 61, over_odds=2.1, under_odds=1.72)], [_read(1, 61)])
    assert _rec(_build(earlier), 1001)['over_odds'] == 2.1


def test_a_read_older_than_the_age_limit_does_not_confirm_the_offer():
    w = world(3)
    w['event_fetches'] = w['event_fetches'][w['event_fetches']['run_kind'] != 'T-60']
    rec = _rec(_build(w), 1001)
    assert rec['exclusion_reason'] == 'stale_confirmation'          # T-90 is 35 min before the decision
    assert np.isnan(rec['p_market_over'])


def test_a_withdrawn_offer_is_not_active():
    w = _add(world(3), [_quote(1, 60, over_odds=None, under_odds=None)])
    assert _rec(_build(w), 1001)['exclusion_reason'] == 'withdrawn'


def test_an_event_with_no_read_has_no_records():
    w = world(3)
    w['event_fetches'] = w['event_fetches'][w['event_fetches']['event_id'] != 1001]
    w['props'] = w['props'][w['props']['event_id'] != 1001]
    out = _build(w)
    assert 1001 not in set(out['records']['event_id'])
    confirmed = out['events'].dropna(subset=['confirmed_at'])
    assert 1001 not in set(confirmed['event_id'])


def test_duplicated_rows_do_not_add_observations():
    w = world(4)
    twice = dict(w, quotes=pd.concat([w['quotes']] * 2), props=pd.concat([w['props']] * 2),
                 event_fetches=pd.concat([w['event_fetches']] * 2))
    a, b = _build(w)['records'], _build(twice)['records']
    assert len(a) == len(b) == 16
    assert a['exclusion_reason'].isna().sum() == b['exclusion_reason'].isna().sum() == 16


def test_a_pair_never_comes_from_two_lines_and_a_half_pair_has_no_market_chance():
    w = world(3)
    # quote stream for night 2: T-90 at 20.5, T-60 moves to 21.5; the state is the T-60 row, whole
    moved = _add(w, [_quote(2, 60, line=21.5, over_odds=1.95, under_odds=1.85)])
    rec = _rec(_build(moved), 1002)
    assert (rec['line'], rec['over_odds'], rec['under_odds']) == (21.5, 1.95, 1.85)
    half = _add(w, [_quote(2, 60, line=21.5, over_odds=1.95, under_odds=None)])
    rec = _rec(_build(half), 1002)
    assert rec['exclusion_reason'] == 'incomplete_pair' and np.isnan(rec['p_market_over'])


def test_two_lines_in_one_read_are_excluded_not_chosen_between():
    w = world(3)
    two = _add(w, [_quote(2, 60, line=19.5), _quote(2, 60, line=21.5)])
    assert _rec(_build(two), 1002)['exclusion_reason'] == 'multiple_lines_no_main_flag'


def test_a_quote_without_its_read_row_makes_the_stream_untrusted():
    w = world(3)
    w = _add(w, [_quote(2, 70, over_odds=2.0, under_odds=1.8)])          # no event_fetches row at T-70
    assert _rec(_build(w), 1002)['exclusion_reason'] == 'quote_without_read'


# --- labels and features ---

def test_labels_settle_only_decided_lines_and_void_is_not_a_loss():
    w = world(3)
    out = _build(w)
    lab = cohort.label(out['records'][out['records']['exclusion_reason'].isna()], w['logs'], w['games'])
    assert set(lab['status']) == {'settled'}
    a = lab[(lab['event_id'] == 1001) & (lab['name_ESPN'] == 'APlayer')].iloc[0]
    assert a['over_won'] == float(_pts(7, 1) > 20.5)
    # A Player doesn't play night 1: void, no label
    logs = w['logs'][~((w['logs']['player_id_ESPN'] == 7) & (w['logs']['game_id'] == 'g6'))]
    games = _games(logs)
    lab = cohort.label(out['records'][out['records']['exclusion_reason'].isna()], logs, games)
    a = lab[(lab['event_id'] == 1001) & (lab['name_ESPN'] == 'APlayer')].iloc[0]
    assert a['status'] == 'void' and np.isnan(a['over_won'])


def _featured(w: dict) -> pd.DataFrame:
    out = _build(w)
    rec = out['records'][out['records']['exclusion_reason'].isna()]
    lab = cohort.label(rec, w['logs'], w['games'])
    return features.add(lab, out['events'], out['records'], w['logs'], cohort.prepare_rotowire(w['rotowire']), CFG)


def test_exposure_counts_observed_games_and_an_unread_game_is_not_an_unoffered_one():
    w = world(6)
    f = _featured(w).set_index(['event_id', 'name_ESPN'])
    a = f.loc[(1005, 'APlayer')]
    assert (a['exp_num'], a['exp_den'], a['offer_exposure_prior']) == (5, 5, 1.0)
    # night 2 not read at all: not in the denominator, exposure not lowered
    unread = dict(w, event_fetches=w['event_fetches'][w['event_fetches']['event_id'] != 1002],
                  props=w['props'][w['props']['event_id'] != 1002], quotes=w['quotes'][w['quotes']['event_id'] != 1002])
    a = _featured(unread).set_index(['event_id', 'name_ESPN']).loc[(1005, 'APlayer')]
    assert (a['exp_num'], a['exp_den'], a['offer_exposure_prior']) == (4, 4, 1.0)
    # night 2 read but A Player not offered: in the denominator, not in the numerator
    q, p = w['quotes'], w['props']
    unoffered = dict(w, quotes=q[~((q['event_id'] == 1002) & (q['name_ESPN'] == 'APlayer'))],
                     props=p[~((p['event_id'] == 1002) & (p['name_ESPN'] == 'APlayer'))])
    a = _featured(unoffered).set_index(['event_id', 'name_ESPN']).loc[(1005, 'APlayer')]
    assert (a['exp_num'], a['exp_den']) == (4, 5)


def test_exposure_is_missing_below_the_minimum_never_zero():
    f = _featured(world(3)).set_index(['event_id', 'name_ESPN'])
    first = f.loc[(1000, 'APlayer')]
    assert first['exp_den'] == 0 and np.isnan(first['offer_exposure_prior']) and first['exp_missing'] == 1


def test_an_out_player_is_not_in_the_pool():
    w = world(6)
    rw = w['rotowire'].copy()
    rw.loc[(rw['name'] == 'A Player') & (rw['game_date'] == '2026-11-04'), 'play_pct'] = 0
    a = _featured(dict(w, rotowire=rw)).set_index(['event_id', 'name_ESPN']).loc[(1005, 'APlayer')]
    assert a['exp_den'] == 4


def test_last_game_surprise_uses_the_rate_from_before_that_game():
    from metrics import minutes_rate
    w = world(6)
    f = _featured(w).set_index(['event_id', 'name_ESPN'])
    logs = w['logs'][w['logs']['player_id_ESPN'] == 7]
    last = logs[logs['Date'] < FIRST + pd.Timedelta(days=4)].iloc[-1]
    prior = logs[logs['Date'] < last['Date']]
    rate = minutes_rate(prior, 2026, None, 'PTS')['rate']
    assert f.loc[(1004, 'APlayer'), 'last_game_surprise'] == pytest.approx(last['PTS'] - last['MIN'] * rate)


def test_a_later_night_changes_no_earlier_record_feature_or_prediction():
    a, b = run(world(10), CFG, with_b1=False), run(world(12), CFG, with_b1=False)
    cols = ['event_id', 'name_ESPN', 'line', 'over_odds', 'under_odds', 'offer_exposure_prior', 'exp_num',
            'exp_den', 'last_game_surprise', 'min_dev', 'fga_dev', 'over_won']
    early = b['cohort'][b['cohort']['event_id'] < 1010][cols].reset_index(drop=True)
    pd.testing.assert_frame_equal(a['cohort'][cols].reset_index(drop=True), early)
    keep = ['event_id', 'name_ESPN', 'block_start', 'p_b0', 'p_b2', 'p_b3']
    pa = a['predictions'][keep]
    both = pa.merge(b['predictions'][keep], on=['event_id', 'name_ESPN'], suffixes=('', '_later'))
    assert len(both) == len(pa) > 0                 # every earlier prediction is still there...
    for c in ['block_start', 'p_b0', 'p_b2', 'p_b3']:  # ...unchanged
        assert (both[c] == both[f'{c}_later']).all(), c


# --- models ---

def test_blocks_train_only_on_nights_before_them():
    r = run(world(10), CFG, with_b1=False)
    for fit in r['fits']:
        assert fit['train_last_night'] < fit['block_start']
    # results of a block's own nights don't change its predictions
    labelled = r['cohort'].copy()
    first = r['blocks'][0]
    flipped = labelled.copy()
    inside = flipped['night'].isin(first['nights'])
    flipped.loc[inside, 'over_won'] = 1 - flipped.loc[inside, 'over_won']
    pa = models.walk_forward(labelled, CFG)['predictions']
    pb = models.walk_forward(flipped, CFG)['predictions']
    sel = pa['block_start'] == first['start']
    np.testing.assert_allclose(pa.loc[sel, ['p_b2', 'p_b3']].values, pb.loc[sel, ['p_b2', 'p_b3']].values)


def test_ridge_shrinks_the_new_terms_and_leaves_the_market_terms_free():
    rng = np.random.default_rng(0)
    X = np.column_stack([np.ones(400), rng.normal(size=400), rng.normal(size=400)])
    y = (rng.random(400) < 0.5).astype(float)
    free = models.fit_logistic(X, y)
    pen = models.fit_logistic(X, y, np.array([0, 0, 1e6]))
    assert abs(pen[2]) < 1e-4 < abs(free[2])


# --- selection ---

def _picks(w: dict, cfg=CFG):
    r = run(w, cfg, with_b1=False)
    return r, r['picks']


def test_at_most_one_pick_per_game_per_model_and_band():
    r, picks = _picks(world(10))
    assert len(picks)
    assert not picks.duplicated(['band', 'model', 'game_id']).any()


def test_a_void_gets_no_replacement_and_changes_no_pick():
    w = world(10)
    r, picks = _picks(w)
    chosen = picks.iloc[0]
    # the chosen player doesn't play: his line is void, the same side stays the pick
    pid = {v[0].replace(' ', ''): k for k, v in PLAYERS.items()}[chosen['name_ESPN']]
    night = r['cohort'].set_index(['event_id', 'name_ESPN']).loc[(chosen['event_id'], chosen['name_ESPN']), 'night']
    logs = w['logs'][~((w['logs']['player_id_ESPN'] == pid) & (w['logs']['Date'] == night))]
    r2, picks2 = _picks(dict(w, logs=logs, games=_games(logs)))
    key = ['band', 'model', 'game_id', 'name_ESPN', 'side']
    pd.testing.assert_frame_equal(picks[key].reset_index(drop=True), picks2[key].reset_index(drop=True))
    again = picks2[(picks2['game_id'] == chosen['game_id']) & (picks2['band'] == chosen['band'])
                   & (picks2['model'] == chosen['model'])].iloc[0]
    assert again['result'] == 'void' and again['profit_net'] == 0


def test_prices_after_the_decision_do_not_change_the_picks():
    w = world(10)
    _, a = _picks(w)
    later = [_quote(i, 30, name=n.replace(' ', ''), line=v + 0.5, over_odds=2.25, under_odds=1.6)
             for i in range(10) for n, _, v in PLAYERS.values()]
    _, b = _picks(_add(w, later, [_read(i, 30) for i in range(10)]))
    key = ['band', 'model', 'game_id', 'name_ESPN', 'side', 'odds']
    pd.testing.assert_frame_equal(a[key].reset_index(drop=True), b[key].reset_index(drop=True))


def test_ties_are_broken_without_the_result():
    rows = pd.DataFrame({'event_id': [1, 1], 'game_id': ['g', 'g'], 'night': [FIRST] * 2, 'segment': ['final'] * 2,
                         'name_ESPN': ['X', 'Y'], 'player_id_ESPN': [5, 3], 'status': ['settled'] * 2,
                         'side': ['Over', 'Over'], 'odds': [1.9, 1.9], 'p_b0': [0.52, 0.52], 'result': ['win', 'loss']})
    assert selection.pick(rows, 'b0', [1.7, 2.0], False)['name_ESPN'].tolist() == ['Y']
    assert selection.pick(rows.assign(result=['loss', 'win']), 'b0', [1.7, 2.0], False)['name_ESPN'].tolist() == ['Y']


# --- determinism, verdict, production untouched ---

def test_two_runs_give_the_same_predictions_picks_and_report():
    from backtest.market_behavior.report import render
    a, b = run(world(10), CFG, with_b1=False), run(world(10), CFG, with_b1=False)
    pd.testing.assert_frame_equal(a['predictions'], b['predictions'])
    pd.testing.assert_frame_equal(a['picks'], b['picks'])
    assert render(a) == render(b)


def test_too_little_data_is_inconclusive():
    r = run(world(10), CFG, with_b1=False)
    assert r['verdict']['verdict'] == 'inconclusive'
    assert any('settled lines every model priced' in w for w in r['verdict']['why'])


def test_verdict_rules():
    cfg = CFG | {'min_final_nights': 1, 'min_final_lines': 1, 'min_final_picks': 1}
    counts = {'nights': 9, 'lines': 999, 'picks': 99}
    good = {'mean': 5.0, 'low': 1.0, 'high': 9.0}
    flat = {'mean': 0.0, 'low': -2.0, 'high': 2.0}
    ll_good = {'diff': {'b2': {'log_loss': {'mean': -0.004, 'low': -0.007, 'high': -0.001}}}}
    ll_flat = {'diff': {'b2': {'log_loss': {'mean': 0.0, 'low': -0.001, 'high': 0.001}}}}
    ms = ['b0', 'b2', 'b3']
    assert evaluate.verdict(ll_flat, {'b0': {'hit': good}, 'b2': {'hit': good}}, counts, ms, cfg)['verdict'] \
        == 'improved_selection'
    assert evaluate.verdict(ll_good, {'b0': {'hit': flat}, 'b2': {'hit': flat}}, counts, ms, cfg)['verdict'] \
        == 'forecast_only'
    assert evaluate.verdict(ll_flat, {'b0': {'hit': flat}, 'b2': {'hit': flat}}, counts, ms, cfg)['verdict'] \
        == 'no_improvement'
    wide = {'mean': 1.0, 'low': -10.0, 'high': 12.0}
    assert evaluate.verdict(ll_flat, {'b0': {'hit': wide}, 'b2': {'hit': wide}}, counts, ms, cfg)['verdict'] \
        == 'inconclusive'


def _sha(path: str) -> str:
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def test_b1_replay_never_reads_the_calibration_file(monkeypatch):
    import models as prod_models

    def boom(*a, **k):
        raise AssertionError("calibration.json read")
    for name in ('load_calibration', 'calibration_status', 'load_green_edge', '_calibration_file'):
        monkeypatch.setattr(prod_models, name, boom)
    w = world(4)
    out = _build(w)
    rec = out['records'][out['records']['exclusion_reason'].isna()]
    rw = cohort.prepare_rotowire(features._rotowire_ids(cohort.prepare_rotowire(w['rotowire']), w['logs'],
                                                        rec['night'].unique()).drop(columns=['game_date_ts',
                                                                                             'fetched_ts']))
    raw = models.b1_raw(rec, w['logs'], w['games'], rw)
    assert raw.notna().all() and raw.between(0, 100).all()


def test_the_experiment_touches_no_production_file(data_dir, monkeypatch):
    import decisions
    import safe_io
    from backtest import calibrate
    from espn_scraper import storage
    guarded = [os.path.join(ROOT, 'dashboard', 'decisions.py'), os.path.join(ROOT, 'data', 'backtest',
                                                                             'calibration.json')]
    before = {p: _sha(p) for p in guarded if os.path.exists(p)}
    assert decisions.ADMITTED_THRESHOLD is None

    def boom(*a, **k):
        raise AssertionError("production write")
    for mod, name in ((storage, 'append_snapshot'), (storage, 'write_replay'), (calibrate, 'calibrate'),
                      (calibrate, 'refresh')):
        monkeypatch.setattr(mod, name, boom)
    written = []
    real = safe_io.atomic_write_text
    monkeypatch.setattr(safe_io, 'atomic_write_text', lambda path, *a, **k: (written.append(path),
                                                                             real(path, *a, **k)))
    out = os.path.join(str(data_dir), 'mb_out')
    write(run(world(10), CFG, with_b1=False), out)
    assert all(os.path.abspath(p).startswith(os.path.abspath(out)) for p in written)
    assert {p: _sha(p) for p in before} == before
    assert decisions.ADMITTED_THRESHOLD is None
    assert sorted(os.listdir(out)) == ['config.json', 'picks.parquet', 'predictions.parquet', 'records.parquet',
                                       'report.md']
    assert not os.listdir(os.path.join(str(data_dir), 'data', '2026'))


def test_b1_replay_matches_the_production_replay_on_the_same_inputs():
    from nightly import recompute_props
    w = world(4)
    out = _build(w)
    rec = out['records'][out['records']['exclusion_reason'].isna() & (out['records']['event_id'] == 1003)]
    rw = cohort.prepare_rotowire(features._rotowire_ids(cohort.prepare_rotowire(w['rotowire']), w['logs'],
                                                        rec['night'].unique()).drop(columns=['game_date_ts',
                                                                                             'fetched_ts']))
    ours = models.b1_raw(rec, w['logs'], w['games'], rw)
    rows = rec.assign(start_time=rec['start_time'].dt.strftime('%Y-%m-%dT%H:%M:%SZ'),
                      player_id_ESPN=rec['player_id_ESPN'].astype(int).astype(object))
    lineups = cohort.lineups_at(rw, rec['night'].iloc[0], rec['decision_at'].iloc[0])
    theirs = recompute_props(rows, w['logs'], w['games'], lineups, pd.DataFrame(), rec['night'].iloc[0], full=True)
    np.testing.assert_allclose(ours.values, pd.to_numeric(theirs['raw over %']).values, atol=1e-9)


def test_a_read_from_a_run_that_lasted_past_the_decision_is_not_used():
    w = world(3)
    stamp = _stamp(_tip(1) - pd.Timedelta(minutes=60))
    slept = pd.DataFrame([{'started_at': stamp, 'job': 'snapshot', 'command': 'scheduled T-60', 'exit_code': 0,
                           'seconds': 55832.7, 'summary': 'the computer slept'}])
    slept = pd.concat([w['run_log'], slept], ignore_index=True)
    out = cohort.build(w['props'], w['quotes'], w['event_fetches'], w['logs'], w['games'], CFG, slept)
    rec = _rec(out, 1001)
    assert rec['exclusion_reason'] == 'stale_confirmation'      # only the T-90 read is left, 35 min old
    assert out['events'].set_index('event_id').loc[1001, 'late_reads'] == 1
    rec = _rec(cohort.build(w['props'], w['quotes'], w['event_fetches'], w['logs'], w['games'], CFG,
                            w['run_log']), 1001)
    assert rec['exclusion_reason'] is None and rec['confirmed_at'] == _tip(1) - pd.Timedelta(minutes=60)


def _rotowire_out(w: dict, night: int, minutes_before_tip: int, name: str = 'A Player') -> dict:
    """A new RotoWire version of that night, saved `minutes_before_tip` before tip-off, with `name` out."""
    day = (FIRST + pd.Timedelta(days=night)).strftime('%Y-%m-%d')
    rw = w['rotowire']
    version = rw[rw['game_date'] == day].copy()
    version['fetched_at'] = _stamp(_tip(night) - pd.Timedelta(minutes=minutes_before_tip))
    version.loc[version['name'] == name, ['play_pct', 'role', 'injury']] = [0, 'may_not_play', 'Out']
    return dict(w, rotowire=pd.concat([rw, version], ignore_index=True))


def _b1(w: dict) -> pd.Series:
    out = _build(w)
    rec = out['records'][out['records']['exclusion_reason'].isna()]
    rw = cohort.prepare_rotowire(features._rotowire_ids(cohort.prepare_rotowire(w['rotowire']), w['logs'],
                                                        rec['night'].unique()).drop(columns=['game_date_ts',
                                                                                             'fetched_ts']))
    raw = models.b1_raw(rec, w['logs'], w['games'], rw)
    return pd.Series(raw.values, index=pd.MultiIndex.from_frame(rec[['event_id', 'name_ESPN']]))


def test_a_lineup_saved_after_the_decision_changes_nothing_and_one_saved_before_does():
    w = world(6)
    # A Player missed a game in October, so his absence moves his teammate's projection when RotoWire lists him out
    logs = w['logs'][~((w['logs']['player_id_ESPN'] == 7) & (w['logs']['Date'] == pd.Timestamp('2026-10-28')))]
    w = dict(w, logs=logs, games=_games(logs))
    base_f = _featured(w).set_index(['event_id', 'name_ESPN'])
    base_b1 = _b1(w)
    late = _rotowire_out(w, 3, 30)                                     # saved at T-30: after the decision
    f = _featured(late).set_index(['event_id', 'name_ESPN'])
    pd.testing.assert_frame_equal(base_f[['exp_num', 'exp_den']], f[['exp_num', 'exp_den']])
    pd.testing.assert_series_equal(base_b1, _b1(late))
    early = _rotowire_out(w, 3, 70)                                    # saved at T-70: before it
    assert _featured(early).set_index(['event_id', 'name_ESPN']).loc[(1005, 'APlayer'), 'exp_den'] == \
        base_f.loc[(1005, 'APlayer'), 'exp_den'] - 1
    assert _b1(early).loc[(1003, 'BPlayer')] != base_b1.loc[(1003, 'BPlayer')]   # his teammate is out


def test_b1_calibration_pool_holds_only_lines_settled_before_the_block():
    l22 = pd.DataFrame({'game_date': pd.to_datetime(['2022-12-01']), 'source': ['2022']})
    sb = pd.DataFrame({'game_date': pd.to_datetime(['2026-11-03', '2026-11-04', '2026-11-05']),
                       'source': ['superbet'] * 3})
    pool = models.b1_pool(pd.Timestamp('2026-11-04'), l22, sb)
    assert sorted(pool['game_date'].dt.strftime('%Y-%m-%d')) == ['2022-12-01', '2026-11-03']


# --- v2 corrections (code review of PR #44) ---

def _late_slot(w: dict, i: int, seconds_late: int) -> dict:
    """Night i's T-60 read stamped `seconds_late` after tip − 60 (the loop got to the slot late)."""
    w = dict(w)
    old = _stamp(_tip(i) - pd.Timedelta(minutes=60))
    new = _stamp(_tip(i) - pd.Timedelta(minutes=60) + pd.Timedelta(seconds=seconds_late))
    w['event_fetches'] = w['event_fetches'].replace({'fetched_at': {old: new}})
    w['props'] = w['props'].replace({'fetched_at': {old: new}})
    w['run_log'] = pd.concat([w['run_log'], pd.DataFrame([{'started_at': new, 'job': 'snapshot', 'command': 't',
                                                            'exit_code': 0, 'seconds': 55.0, 'summary': ''}])],
                             ignore_index=True)
    return w


def test_a_t60_slot_stamped_a_little_late_still_decides_and_moves_the_decision():
    w = _late_slot(world(3), 1, 21)
    out = _build(w)
    rec = _rec(out, 1001)
    assert rec['exclusion_reason'] is None
    assert rec['confirmed_at'] == _tip(1) - pd.Timedelta(minutes=60) + pd.Timedelta(seconds=21)
    assert rec['decision_at'] == _tip(1) - pd.Timedelta(minutes=55) + pd.Timedelta(seconds=21)
    # v1 dropped it: the game fell back to the T-90 read and went stale
    v1 = cohort.build(w['props'], w['quotes'], w['event_fetches'], w['logs'], w['games'],
                      CFG | {'slot_tolerance_min': 0}, w['run_log'])
    assert _rec(v1, 1001)['exclusion_reason'] == 'stale_confirmation'
    # a lineup saved between the nominal and the moved decision counts; one after the moved decision doesn't
    assert cohort.lineups_at(cohort.prepare_rotowire(_rotowire_out(w, 1, 55 - 0)['rotowire']), FIRST + pd.Timedelta(
        days=1), rec['decision_at'])['fetched_ts'].max() == _tip(1) - pd.Timedelta(minutes=55)


def test_a_slot_stamped_well_after_tip_minus_60_does_not_move_the_decision():
    w = _late_slot(world(3), 1, 4 * 60)                                   # 4 min late: beyond the tolerance
    assert _rec(_build(w), 1001)['exclusion_reason'] == 'stale_confirmation'


def test_a_scheduled_read_without_a_run_log_row_is_not_used():
    w = world(3)
    stamp = _stamp(_tip(1) - pd.Timedelta(minutes=60))
    w = dict(w, run_log=w['run_log'][w['run_log']['started_at'] != stamp])
    out = _build(w)
    assert _rec(out, 1001)['exclusion_reason'] == 'stale_confirmation'
    assert out['events'].set_index('event_id').loc[1001, 'late_reads'] == 1
    # matched within a few seconds of the stamp, it is
    near = _stamp(_tip(1) - pd.Timedelta(minutes=60) + pd.Timedelta(seconds=2))
    w2 = dict(w, run_log=pd.concat([w['run_log'], pd.DataFrame([{'started_at': near, 'job': 'quotes',
                                                                 'command': 't', 'exit_code': 0, 'seconds': 50.0,
                                                                 'summary': ''}])], ignore_index=True))
    assert _rec(_build(w2), 1001)['exclusion_reason'] is None


def test_a_game_whose_tip_off_moved_is_left_out():
    w = world(3)
    ef = w['event_fetches'].copy()
    first = ef.index[(ef['event_id'] == 1001)][0]
    ef.loc[first, 'start_time'] = _stamp(_tip(1) - pd.Timedelta(hours=1))
    assert _rec(_build(dict(w, event_fetches=ef)), 1001)['exclusion_reason'] == 'start_time_changed'


def test_a_trailing_partial_block_waits_until_it_is_whole():
    nights = list(pd.date_range('2026-11-01', periods=8))
    cfg = CFG | {'warmup_nights': 3, 'block_nights': 2, 'final_test_min_nights': 2}
    plan = models.blocks(nights, cfg)
    assert [len(b['nights']) for b in plan] == [2, 2]                    # night 8 waits
    assert [b['segment'] for b in plan] == ['development', 'final']
    assert [len(b['nights']) for b in models.blocks(nights, cfg | {'complete_blocks_only': False})] == [2, 2, 1]
