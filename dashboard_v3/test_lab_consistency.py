"""One game, one line, one verdict: every helper that shows a past game against Superbet's line judges it by the
same line (the last before tip-off) and the same side, so no two pages can disagree about it (the P2 card said
4 Over / 1 Under while the chart beside it read 3 / 2). Run with: python -m pytest dashboard_v3"""
import pandas as pd

from nba_core.analysis import last_game_line, settle_lines
from insights import line_streaks
from nightly import night_props
from reasons import line_record, line_record_nights
from tracking import settle_props, star_lines

NIGHTS = ['2026-10-21', '2026-10-23', '2026-10-25', '2026-10-27']
POINTS = [26.0, 27.0, 28.0, 21.0]


def _prop(night, fetched, line, pick='Over', eval_side='Under', model_pct=55.0):
    return {'fetched_at': f'{night}T{fetched}:00Z', 'name': 'A Player', 'name_ESPN': 'APlayer', 'home': 'bos',
            'away': 'ny', 'bet_type': 'PTS', 'line': line, 'event_id': NIGHTS.index(night) + 1,
            'start_time': f'{night}T23:30:00Z', 'over_odds': 1.9, 'under_odds': 1.9, 'player_id_ESPN': 7,
            'pick': pick, 'eval_side': eval_side, 'model_pct': model_pct, 'edge_pp': 2.4, 'edge_low': -3.0,
            'proj_avg': 22.0}


def _data():
    # each night the line opens at 25.5 and moves to 26.5 before tip-off; on 21.10 he scores 26: Over the
    # opening line, Under the last one
    snaps = pd.DataFrame([row for n in NIGHTS for row in (_prop(n, '10:00', 25.5), _prop(n, '22:00', 26.5))])
    logs = pd.DataFrame({'player_id_ESPN': 7, 'player_name_ESPN': 'APlayer', 'Date': pd.to_datetime(NIGHTS),
                         'PTS': POINTS, 'team': 'ny', 'position_group': 'G', 'MIN': 30.0})
    games = pd.DataFrame({'date': pd.to_datetime(NIGHTS), 'home': 'bos', 'away': 'ny', 'home_score': 110,
                          'away_score': 101, 'season_id': 2026})
    return snaps, logs, games


def test_every_helper_judges_a_past_game_by_the_last_line_before_tip_off():
    snaps, logs, games = _data()
    first_night = pd.Timestamp(NIGHTS[0])
    lines = settle_lines(snaps, logs, games)
    mine = lines[pd.to_datetime(lines['game_date']) == first_night].iloc[0]
    assert (mine['line'], mine['open line'], mine['actual']) == (26.5, 25.5, 26.0)
    night = night_props(snaps, logs, games, NIGHTS[0]).iloc[0]
    assert (night['line'], night['open line']) == (26.5, 25.5)
    records = settle_props(snaps, logs, games)                         # what P2 and the streaks read
    nights = line_record_nights(records, 7, 'PTS', '2026-11-01')
    assert nights['line'].tolist() == [26.5] * 4
    assert nights['diff'].tolist() == line_record(records, 7, 'PTS', '2026-11-01').tolist()
    # the same game is Under (26 against 26.5) on every page
    assert mine['line error'] < 0 and night['line error'] < 0 and nights['diff'].iloc[0] < 0
    last = last_game_line(lines, 7, 'PTS', '2026-10-28')
    assert last['line'] == 26.5 and last['actual'] == 21.0
    streak = line_streaks(records, min_len=1)
    assert streak['last line'].iloc[0] == 26.5 and streak['side'].iloc[0] == 'Under'


def test_previous_night_judges_the_side_the_stars_rate():
    snaps, logs, games = _data()
    night = night_props(snaps, logs, games, NIGHTS[0]).iloc[0]
    rated = star_lines(snaps)
    rated = rated[pd.to_datetime(rated['start_time'], utc=True) == pd.Timestamp(f'{NIGHTS[0]}T23:30:00Z')]
    assert night['pick'] == rated['pick'].iloc[0] == 'Under'          # the evaluated side, not the saved pick
    assert night['model_pct'] == 45.0 and pd.isna(night['edge_pp'])     # the chance follows the side it's shown for
    assert night['result'] == 'win'                                    # 26 under the last line 26.5
