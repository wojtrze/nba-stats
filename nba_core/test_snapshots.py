"""Evaluations, reviews and placed bets persist, and changes are measured from three reference points."""
import json
import os
import subprocess
import sys

import pandas as pd
import pytest

from nba_core import selection as sel
from nba_core import snapshots as snap
from nba_core.pricing_contract import ANALYSIS_PROFILE
from tests import v3_slates as slates

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = {'odds_fetched_at': slates.FETCHED, 'lineup_fetched_at': slates.FETCHED, 'stats_through': '2026-10-21',
           'model_version': 'm1', 'calibration_id': 'c1'}


def _evaluate(priced, at=slates.NOW, **kw):
    ctx = {'now': at, 'odds_fetched_at': slates.FETCHED, 'lineups': slates.lineups(('bos', 'ny'))} | kw
    return snap.evaluation_records(sel.select(priced, **ctx), at, SOURCES | kw.get('sources', {}))


def _slate(odds=1.91, line=22.5, **changes):
    row = slates.line(11, 'bos', 1, p_win=0.53, odds=odds, line_=line) | {'proj avg': 23.5} | changes
    return pd.DataFrame([row, slates.line(21, 'ny', 1, p_win=0.50)])


def _of(records, market='P:1:11:PTS'):
    return records[records['market_id'] == market].iloc[0]


def test_the_evaluation_id_changes_with_every_input_and_only_then():
    base = _of(_evaluate(_slate()))['evaluation_id']
    assert _of(_evaluate(_slate()))['evaluation_id'] == base
    assert _of(_evaluate(_slate(), at=slates.NOW + pd.Timedelta(minutes=5)))['evaluation_id'] == base
    for change in ({'line': 21.5}, {'odds': 1.83}, {'RotoWire': 'Ques 75%'}, {'proj avg': 24.0}):
        assert _of(_evaluate(_slate(**change)))['evaluation_id'] != base, change
    other_model = snap.evaluation_records(sel.select(_slate(), now=slates.NOW), slates.NOW,
                                          SOURCES | {'model_version': 'm2'})
    assert _of(other_model)['evaluation_id'] != base


def test_records_carry_the_contract_numbers_sources_and_versions():
    r = _of(_evaluate(_slate()))
    for col in snap.EVALUATION_COLUMNS:
        assert col in r.index
    assert r['night'] == '2026-10-22' and r['odds_fetched_at'] == '2026-10-22T19:30:00Z'
    assert r['model_version'] == 'm1' and r['calibration_id'] == 'c1' and r['cost_profile'] == 'superbet_standard'
    assert r['p_win'] + r['p_push'] + r['p_lose'] == pytest.approx(1.0)
    assert json.loads(_of(_evaluate(_slate()), 'P:1:21:PTS')['rejection_values']) == {}


def test_writing_is_idempotent_and_never_in_analysis_mode(data_dir):
    records = _evaluate(_slate())
    assert snap.write_evaluations(records) == 2
    assert snap.write_evaluations(records) == 0                              # a rerun writes nothing
    assert snap.write_evaluations(_evaluate(_slate(odds=1.83))) == 1    # only the moved market
    analysis = snap.evaluation_records(sel.select(_slate(), now=slates.NOW, profile=ANALYSIS_PROFILE),
                                       slates.NOW, SOURCES)
    assert snap.write_evaluations(analysis) == 0
    assert len(snap.load(snap.EVALUATIONS, '2026-10-22')) == 3


def test_a_tier_change_without_an_input_change_is_written_again(data_dir):
    """A teammate's better price takes the team's pick: the first player's inputs didn't move (same evaluation_id),
    but his last saved row must say he is no longer the pick."""
    def team(mate_odds):
        return pd.DataFrame([slates.line(11, 'bos', 1, p_win=0.53, odds=1.91),
                             slates.line(12, 'bos', 1, p_win=0.53, odds=mate_odds),
                             slates.line(21, 'ny', 1, p_win=0.50)])
    first = _evaluate(team(1.80))
    assert _of(first)['tier'] == sel.WATCHLIST
    assert snap.write_evaluations(first) == 3
    second = _evaluate(team(1.99))
    assert _of(second)['evaluation_id'] == _of(first)['evaluation_id']
    assert _of(second)['tier'] == sel.REJECTED
    assert snap.write_evaluations(second) == 2                  # the teammate's new price + this tier change
    assert snap.write_evaluations(second) == 0                  # still idempotent
    saved = snap.load(snap.EVALUATIONS, '2026-10-22')
    assert saved[saved['market_id'] == 'P:1:11:PTS'].iloc[-1]['tier'] == sel.REJECTED


def test_an_offer_that_moves_away_and_back_is_written_again(data_dir):
    """1.91 -> 1.83 -> 1.91: the market's last saved row must be the 1.91 evaluation the page shows again."""
    assert snap.write_evaluations(_evaluate(_slate())) == 2
    assert snap.write_evaluations(_evaluate(_slate(odds=1.83))) == 1
    assert snap.write_evaluations(_evaluate(_slate())) == 1
    assert snap.write_evaluations(_evaluate(_slate())) == 0
    saved = snap.load(snap.EVALUATIONS, '2026-10-22')
    assert saved[saved['market_id'] == 'P:1:11:PTS'].iloc[-1]['odds_side'] == 1.91


def test_a_pick_superbet_withdraws_is_no_longer_a_pick_at_tip_off(data_dir):
    from nba_core import review
    assert snap.write_evaluations(_evaluate(_slate())) == 2
    later = slates.NOW + pd.Timedelta(hours=1)
    rest = _evaluate(_slate().iloc[1:], at=later, odds_fetched_at=later)      # player 11's line is gone
    assert snap.write_evaluations(rest) == 1
    assert snap.write_evaluations(rest) == 0
    saved = snap.load(snap.EVALUATIONS, '2026-10-22')
    gone = saved[saved['market_id'] == 'P:1:11:PTS'].iloc[-1]
    assert gone['rejection'] == snap.WITHDRAWN and gone['tier'] == sel.REJECTED
    assert list(review.picks_at_tip(saved)['market_id']) == ['P:1:21:PTS']


def test_since_bet_compares_the_lineup_only_when_the_bet_knows_it(data_dir):
    records = _evaluate(_slate(RotoWire='starter'))
    snap.write_evaluations(records)
    bet = {'kind': 'prop', 'event_id': 1, 'player_id_ESPN': 11, 'bet_type': 'PTS', 'side': 'Over', 'line': 22.5,
           'odds': 1.91, 'placed_at': '2026-10-22T20:05:00Z'}
    saved = snap.load(snap.EVALUATIONS, '2026-10-22')
    for extra in ({}, {'evaluation_id': _of(records)['evaluation_id']}):
        ch = snap.changes(records, saved, bets=pd.DataFrame([bet | extra])).set_index('market_id')
        assert ch.loc['P:1:11:PTS', snap.BET] == {}, extra
    now = _evaluate(_slate(RotoWire='Ques 50%'))
    ch = snap.changes(now, saved, bets=pd.DataFrame([bet | {'evaluation_id': _of(records)['evaluation_id']}]))
    assert ch.set_index('market_id').loc['P:1:11:PTS', snap.BET] == {'lineup': ('starter', 'Ques 50%')}


def test_changes_since_first_since_review_and_since_bet(data_dir):
    first = _evaluate(_slate())
    snap.write_evaluations(first)
    later = slates.NOW + pd.Timedelta(hours=1)
    reviewed = _evaluate(_slate(line=22.0, odds=1.95), at=later, odds_fetched_at=later)
    snap.write_evaluations(reviewed)
    snap.write_review(reviewed, later)
    bets = pd.DataFrame([{'kind': 'prop', 'event_id': 1, 'player_id_ESPN': 11, 'bet_type': 'PTS', 'side': 'Over',
                          'line': 22.0, 'odds': 1.95, 'rec_line': 22.0, 'rec_odds': 1.95, 'exec_line': 22.0,
                          'exec_odds': 1.93, 'placed_at': '2026-10-22T21:05:00Z'}])
    latest = slates.NOW + pd.Timedelta(hours=2)
    now = _evaluate(_slate(line=21.5, odds=1.83), at=latest, odds_fetched_at=latest)
    snap.write_evaluations(now)
    ch = snap.changes(now, snap.load(snap.EVALUATIONS, '2026-10-22'), snap.load(snap.REVIEWS), bets)
    row = ch.set_index('market_id').loc['P:1:11:PTS']
    assert row[snap.FIRST] == {'line': (22.5, 21.5), 'odds': (1.91, 1.83)}
    assert row[snap.REVIEW] == {'line': (22.0, 21.5), 'odds': (1.95, 1.83)}
    assert row[snap.BET] == {'line': (22.0, 21.5), 'odds': (1.93, 1.83)}          # the execution price
    assert row['freshness'] == snap.CHANGED and row['reviewed_at'] == reviewed['fetched_at'].iloc[0]
    still = ch.set_index('market_id').loc['P:1:21:PTS']
    assert still[snap.REVIEW] == {} and still[snap.BET] is None and still['freshness'] == snap.CURRENT


def test_a_lineup_change_is_a_move_and_stale_odds_are_stale(data_dir):
    snap.write_evaluations(_evaluate(_slate()))
    now = _evaluate(_slate(RotoWire='Ques 50%'))
    ch = snap.changes(now, snap.load(snap.EVALUATIONS, '2026-10-22')).set_index('market_id')
    assert ch.loc['P:1:11:PTS', snap.FIRST] == {'lineup': (None, 'Ques 50%')}
    stale = _evaluate(_slate(), odds_fetched_at=slates.NOW - pd.Timedelta(hours=4))
    assert set(snap.changes(stale, stale)['freshness']) == {snap.STALE}


RESTART = """
import sys, json
sys.path.insert(0, {root!r})
from nba_core import snapshots as snap
ev = snap.load(snap.EVALUATIONS, '2026-10-22')
rv = snap.load(snap.REVIEWS)
now = ev[ev['fetched_at'] == ev['fetched_at'].max()]
ch = snap.changes(now, ev, rv).set_index('market_id')
print(json.dumps({{'first': ch.loc['P:1:11:PTS', snap.FIRST], 'review': ch.loc['P:1:11:PTS', snap.REVIEW]}}))
"""


@pytest.mark.integration
def test_changes_survive_a_restart(data_dir):
    snap.write_evaluations(_evaluate(_slate()))
    snap.write_review(_evaluate(_slate()), slates.NOW)
    later = slates.NOW + pd.Timedelta(hours=1)
    snap.write_evaluations(_evaluate(_slate(odds=1.83), at=later, odds_fetched_at=later))
    done = subprocess.run([sys.executable, '-c', RESTART.format(root=ROOT)], cwd=data_dir, capture_output=True,
                          text=True, timeout=120)
    assert done.returncode == 0, done.stderr
    got = json.loads(done.stdout.strip().splitlines()[-1])
    assert got == {'first': {'odds': [1.91, 1.83]}, 'review': {'odds': [1.91, 1.83]}}


def test_old_bet_files_are_upgraded_and_keep_their_rows(tmp_path):
    from bets import BET_FIELDS, load_bets, save_bets
    path = str(tmp_path / 'my_bets.csv')
    old = BET_FIELDS[:BET_FIELDS.index('edge_low') + 1]
    pd.DataFrame([{'bet_id': 'a1', 'kind': 'prop', 'odds': 1.9}]).reindex(columns=old).to_csv(path, index=False)
    assert pd.isna(load_bets(path).loc[0, 'exec_odds'])
    save_bets([{'kind': 'prop', 'odds': 1.95, 'rec_odds': 1.95, 'exec_odds': 1.93, 'evaluation_id': 'e1',
                'cost_profile': 'superbet_standard'}], path)
    saved = load_bets(path)
    assert list(saved['bet_id'].iloc[:1]) == ['a1'] and saved.loc[1, 'exec_odds'] == 1.93
    assert saved.loc[1, 'evaluation_id'] == 'e1'


def test_upgrading_an_old_bet_file_keeps_its_values_as_written(tmp_path):
    from bets import BET_FIELDS, save_bets
    path = str(tmp_path / 'my_bets.csv')
    old = BET_FIELDS[:BET_FIELDS.index('edge_low') + 1]
    pd.DataFrame([{'bet_id': '012345678901', 'kind': 'prop', 'player_id_ESPN': '4433083', 'odds': '1.90'},
                  {'bet_id': '000000000002', 'kind': 'prop', 'player_id_ESPN': '', 'odds': '2.05'}])         .reindex(columns=old).to_csv(path, index=False)
    save_bets([{'kind': 'prop', 'odds': 1.95}], path)
    text = open(path, encoding='utf-8').read()
    assert '012345678901' in text and '000000000002' in text and '4433083.0' not in text and ',1.90,' in text


def test_each_source_has_its_own_freshness():
    now = pd.Timestamp('2026-10-22T20:00:00Z')
    s = snap.sources_status(now, odds_fetched_at='2026-10-22T19:30:00Z', lineup_fetched_at='2026-10-22T15:00:00Z',
                            stats_through='2026-10-21', evaluated_with={'model_version': 'm1', 'calibration_id': 'c1'},
                            current={'model_version': 'm1', 'calibration_id': 'c2'})
    assert s['odds']['level'] == 'ok' and s['odds']['age_min'] == 30
    assert s['lineups']['level'] == 'stale'
    assert s['model']['level'] == 'stale'
    assert s['stats']['level'] == 'ok'
    assert snap.sources_status(now)['odds']['level'] == 'missing'
