"""The Props page's pattern cards (core/pattern_card.py): five answers and a track record, no direction before
the test admits a pattern, and a signal whose offer moved isn't shown as live. Run with: python -m pytest
dashboard_v2"""
import pandas as pd
import pytest

from core.pattern_card import cards_for, record_card, signal_card
from i18n import TEXTS

ROW = {'event_id': 1, 'player_id': 7, 'bet_type': 'PTS', 'line': 24.5, 'over_odds': 1.9, 'under_odds': 1.9,
       'side': 'Under'}
RECORDS = {'d': '2026-11-30', 'result': {
    'recognition': {'H11': {'a': {'settled': 198, 'nights': 39, 'ROI after tax %': -20.5},
                            'b': {'settled': 312, 'nights': 27, 'won %': 56.1, 'price %': 55.2,
                                  'won − price pp': 0.9, 'low': -6.2, 'high': 7.6}}},
    'evaluation': {'H11': {'a': {'nights': 3}}}}}
H11 = {'hypothesis': 'H11', 'event_id': 1, 'player_id_ESPN': 7, 'bet_type': 'PTS', 'line': 24.5, 'side': 'Under',
       'odds': 1.9, 'over_odds': 1.9, 'under_odds': 1.9, 'at': pd.Timestamp('2026-12-01T12:00Z'),
       'miss_sd': 1.8, 'push_sd': 0.6, 'prev_line': 20.5, 'prev_actual': 30.0, 'prev_first': 20.5, 'first': 24.5,
       'd_proj': 1.0, 'sd': 5.3, 'prev_night': pd.Timestamp('2026-11-30')}


@pytest.mark.parametrize('lang', ['en', 'pl'])
def test_a_signal_card_answers_five_questions_without_a_direction(lang):
    c = signal_card(H11, ROW, RECORDS, {'H11': {'status': 'untested'}}, lang)
    assert len(c['answers']) == 5 and all(text for _, text in c['answers'])
    assert c['supports'] is None and c['live']
    assert '+0.9' in c['answers'][2][1] and '3' in c['answers'][4][1]       # recognition gap; 3 of 10 nights
    assert '-20.5' in c['track'] or '−20.5' in c['track']
    assert c['mark'] == pd.Timestamp('2026-11-30')


def test_only_an_admitted_pattern_argues_and_a_moved_offer_isnt_live():
    admitted = {'H11': {'status': 'admitted'}}
    assert signal_card(H11, ROW, RECORDS, admitted, 'en')['supports'] is True        # Under, the row's side
    moved = signal_card(H11, ROW | {'line': 25.5}, RECORDS, admitted, 'en')
    assert not moved['live'] and moved['supports'] is None and '25.5' in moved['answers'][3][1]
    worse = signal_card(H11, ROW | {'under_odds': 1.8}, RECORDS, admitted, 'en')
    assert not worse['live']


def test_a_signal_without_a_record_says_so():
    c = signal_card(H11 | {'hypothesis': 'H8', 'prev_at': pd.Timestamp('2026-12-01T11:00Z'), 'prev_over': 0.48},
                    ROW, {'d': '2026-11-30'}, {}, 'en')
    assert c['track'] == TEXTS['pattern.track.none']['en'] and 'No record' in c['answers'][2][1]


def test_the_record_card_needs_three_lines_and_a_lift_to_argue():
    diffs = pd.Series([3.0, -1.0, 4.0, 2.0])
    assert record_card(diffs[:2], ROW, {}, '2026-11-30', 'en') is None
    c = record_card(diffs, ROW, {'status': 'wait', 'nights': 2}, '2026-11-30', 'en')
    assert c['supports'] is None and '3 Over, 1 Under' in c['answers'][0][1]
    lifted = record_card(diffs, ROW, {'status': 'lift', 'over_sign': 1, 'verified': True}, '2026-11-30', 'en')
    assert lifted['supports'] is False                                        # he beats his lines; the row is Under


def test_cards_for_picks_this_players_line_once_per_side():
    signals = pd.DataFrame([H11, H11 | {'at': pd.Timestamp('2026-12-01T13:00Z')},
                            H11 | {'player_id_ESPN': 8}, H11 | {'bet_type': 'REB'}])
    cards = cards_for(ROW, signals, RECORDS, {}, pd.Series(dtype=float), {}, '2026-11-30', 'en')
    assert [c['hypothesis'] for c in cards] == ['H11']
