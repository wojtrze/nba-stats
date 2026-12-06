"""The card's words and numbers (dashboard_v3.parts.bet_card), in both languages."""
import pandas as pd
import pytest

from dashboard_v3.parts import bet_card as bc
from nba_core import selection as sel
from nba_core import snapshots as snap
from tests import v3_slates as slates

SOURCES = {'odds_fetched_at': slates.FETCHED, 'lineup_fetched_at': slates.FETCHED, 'stats_through': '2026-10-21',
           'model_version': 'm1', 'calibration_id': 'c1'}


def _records(scenario):
    priced, ctx = scenario()
    return snap.evaluation_records(sel.select(priced, **ctx), ctx['now'], SOURCES)


def _pick(records, tier):
    return records[records['tier'] == tier].sort_values('rank').iloc[0]


@pytest.mark.parametrize('lang', ['en', 'pl'])
def test_a_watchlist_card_says_how_far_short_and_never_bet(lang):
    r = _pick(_records(slates.complete_no_bet), sel.WATCHLIST)
    c = bc.card(r, lang)
    assert c['head'].startswith('Watchlist #1' if lang == 'en' else 'Obserwowane #1')
    assert f"{-r['margin_pp']:.1f} pp" in c['head']
    assert 'Player 11' in c['bet'] and '1.85' in c['bet']
    labels = [f['label'] for f in c['figures']]
    assert len(labels) == 4 and all(labels)
    assert c['figures'][0]['value'] == f"{100 * r['p_win']:.0f}%"
    assert c['figures'][1]['value'] == f"{r['break_even_pct']:.1f}%"
    assert c['figures'][3]['value'] == f"{r['ev_net_100']:+.1f}"
    assert c['note'] == '' and c['push'] == ''


def test_a_qualifying_card_and_the_untested_note():
    r = _pick(_records(slates.with_qualifying), sel.QUALIFIES)
    assert bc.card(r, 'en')['head'] == '#1 · Qualifies'
    positive = r.copy()
    positive['tier'] = sel.WATCHLIST
    assert 'no betting threshold' in bc.card(positive, 'en')['note']


def test_a_whole_number_line_shows_its_push():
    r = _records(slates.push_line).set_index('market_id').loc['P:1:11:PTS']
    r = r.copy()
    r['market_id'] = 'P:1:11:PTS'
    r['rank'] = 1 if pd.isna(r['rank']) else r['rank']
    assert bc.card(r, 'en')['push'] == 'Push (stake back) 7%'


def test_moves_since_review_or_first_look():
    r = _pick(_records(slates.complete_no_bet), sel.WATCHLIST)
    change = pd.Series({'since_first': {'line': (22.5, 21.5), 'odds': (1.91, 1.83)}, 'since_review': None,
                        'freshness': 'changed'})
    c = bc.card(r, 'en', change)
    assert c['moved'] == 'Since the first look tonight: line 22.5 → 21.5, odds 1.91 → 1.83'
    assert c['status'].startswith('Odds changed')
    change['since_review'] = {'lineup': ('starter', 'Ques 50%')}
    assert bc.card(r, 'en', change)['moved'] == 'Since your last review: RotoWire starting (expected) → Ques 50%'
    change['since_review'] = {}
    assert bc.card(r, 'en', change)['moved'] == ''


def test_only_model_inputs_tested_facts_and_cautions_reach_a_card():
    from reasons import CONTEXT, DRIVER, ECONOMICS, MISPRICING, WARNING
    reasons = [
        {'kind': ECONOMICS, 'supports': False, 'text': 'economics', 'flag': False},
        {'kind': DRIVER, 'supports': True, 'used_by_model': True, 'impact_pp': 0.4, 'text': 'minutes up', 'flag': False},
        {'kind': DRIVER, 'supports': True, 'used_by_model': True, 'impact_pp': 1.2, 'text': 'teammate out',
         'flag': False},
        {'kind': DRIVER, 'supports': False, 'used_by_model': True, 'impact_pp': -0.6, 'text': 'tough matchup',
         'flag': False},
        {'kind': CONTEXT, 'supports': True, 'validation': 'lift', 'verified': True, 'text': 'rested', 'flag': False},
        {'kind': CONTEXT, 'supports': None, 'validation': 'no_lift', 'text': 'home game', 'flag': False},
        {'kind': CONTEXT, 'supports': True, 'validation': 'lift', 'verified': False, 'text': 'stale test',
         'flag': False},
        {'kind': MISPRICING, 'supports': True, 'validation': 'untested', 'text': 'hypothesis', 'flag': False},
        {'kind': WARNING, 'supports': False, 'text': 'only 6 games', 'flag': False},
    ]
    got = bc.card_reasons(reasons)
    assert [r['text'] for r in got['for']] == ['teammate out', 'minutes up', 'rested']
    assert [(r['text'], r['tag']) for r in got['against']] == [('only 6 games', 'caution'), ('tough matchup', 'model')]


@pytest.mark.parametrize('role,word', [('starter ✔', 'starting (confirmed)'), ('starter', 'starting (expected)'),
                                       ('bench', 'bench'), ('', 'not listed yet'), (None, 'not listed yet'),
                                       ('Ques 50%', 'Ques 50%')])
def test_lineup_words(role, word):
    assert bc.lineup_word(role, 'en') == word


def test_a_card_reason_is_its_first_sentence():
    from reasons import DRIVER
    got = bc.card_reasons([{'kind': DRIVER, 'supports': True, 'used_by_model': True, 'impact_pp': 0.3, 'flag': False,
                            'text': 'Out per RotoWire: A, B. The model adds -0.4 RA. More detail here.'}])
    item = got['for'][0]
    assert item['text'] == 'Out per RotoWire: A, B.' and item['full'].endswith('More detail here.')
    assert item['impact_pp'] == 0.3
