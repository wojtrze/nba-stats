"""RotoWire and Superbet parsing, against pages saved on 2026-10-20. Run with: python -m pytest tests"""
import json
import os
from collections import Counter

import pandas as pd
import pytest

from lineup_fetcher import espn_team, parse_game_lines, parse_lineups, players_unlikely_to_play
from name_resolver import NameResolver, normalize
from superbet_fetcher import event_game_odds, event_props, is_nba_event, main_lines

FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures')


@pytest.fixture(scope='module')
def lineups():
    with open(os.path.join(FIXTURES, 'rotowire_lineups.html'), encoding='utf8') as f:
        return parse_lineups(f.read())


@pytest.fixture(scope='module')
def event():
    with open(os.path.join(FIXTURES, 'superbet_event.json'), encoding='utf8') as f:
        return json.load(f)


def test_rotowire_games_and_starters(lineups):
    df = pd.DataFrame(lineups)
    assert set(zip(df['away'], df['home'])) == {('bos', 'det'), ('phi', 'ny'), ('okc', 'sa')}
    starters = df[df['role'] == 'starter']
    assert starters.groupby('team').size().to_dict() == {t: 5 for t in ['bos', 'det', 'phi', 'ny', 'okc', 'sa']}
    bos = starters[starters['team'] == 'bos']
    assert bos['name'].tolist() == ['Derrick White', 'Paul George', 'Jayson Tatum', 'Jordan Walsh', 'Mitchell Robinson']
    assert bos['pos'].tolist() == ['PG', 'SG', 'SF', 'PF', 'C']
    assert (df['game_date'] == '2026-10-20').all() and set(df['lineup_status']) == {'expected'}


def test_rotowire_may_not_play(lineups):
    carter = next(p for p in lineups if p['name'] == 'Devin Carter')
    assert (carter['role'], carter['team'], carter['play_pct'], carter['injury'], carter['rotowire_id']) == \
        ('may_not_play', 'bos', 0, 'Out', 6265)
    unlikely = players_unlikely_to_play(lineups)
    assert {'name': 'Adem Bona', 'team': 'phi', 'likelihood': 50} in unlikely
    assert all(p['likelihood'] < 100 for p in unlikely)


def test_rotowire_team_codes_and_game_lines():
    assert [espn_team(c) for c in ['NYK', 'SAS', 'GSW', 'BOS', 'uta']] == ['ny', 'sa', 'gs', 'bos', 'utah']
    with open(os.path.join(FIXTURES, 'rotowire_lineups.html'), encoding='utf8') as f:
        lines = parse_game_lines(f.read())
    assert lines[0] == {'away': 'bos', 'home': 'det', 'line': 'BOS -120', 'spread': 'BOS -1.5', 'total': '221.5 Pts'}


def test_superbet_player_props(event):
    props = event_props(event)
    counts = Counter(p['bet_type'] for p in props)
    assert {'PTS', 'REB', 'AST', '3PM', 'PA', 'PR', 'RA', 'ARP', 'BLK', 'STL', 'TO'} <= set(counts)
    cade = [p for p in props if p['name'] == 'Cade Cunningham' and p['bet_type'] == 'PTS']
    assert {(p['over_under'], p['line'], p['odds']) for p in cade} == {('Under', 23.5, 1.9), ('Over', 23.5, 1.82)}
    assert cade[0]['home'] == 'det' and cade[0]['away'] == 'bos' and cade[0]['name_ESPN'] == 'CadeCunningham'
    assert counts['PTS'] % 2 == 0   # over and under of every line


def test_superbet_nba_games_are_picked_by_their_teams_not_the_tournament():
    # 08.12.2026: Superbet moved the NBA Cup quarterfinals (ATL-BOS, MEM-SA) from the NBA tournament (164) to one of
    # their own (83781) on the day; filtered by the tournament id, that night's fetch read 0 games
    def listed(match, tournament, sport=4):
        return {'eventId': 1, 'matchName': match, 'tournamentId': tournament, 'sportId': sport}
    assert is_nba_event(listed('Charlotte Hornets·New York Knicks', 164))
    assert is_nba_event(listed('Boston Celtics·San Antonio Spurs', 83781))          # NBA Cup knockout
    assert is_nba_event(listed('LA Clippers·Houston Rockets', 164))                 # an alias
    assert not is_nba_event(listed('Iowa Hawkeyes (K)·Iowa Cyclones (K)', 2175))    # college
    assert not is_nba_event(listed('Fenerbahce·Anadolu Efes', 19114))               # Euroleague
    assert not is_nba_event(listed('Team LeBron·Team Giannis', 164))                # All-Star
    assert not is_nba_event(listed('Boston Celtics·San Antonio Spurs', 83781, sport=1))
    assert not is_nba_event({'eventId': 2, 'tournamentId': 164, 'sportId': 4})       # no match name


def test_superbet_game_odds_and_main_lines(event):
    rows = event_game_odds(event)
    ml = {r['side']: (r['team'], r['odds']) for r in rows if r['market'] == 'ML'}
    assert ml == {'home': ('det', 2.0), 'away': ('bos', 1.78)}
    spread = [r for r in rows if r['market'] == 'SPREAD' and r['side'] == 'home' and r['line'] == -8.5]
    assert spread and spread[0]['team'] == 'det' and spread[0]['odds'] == 3.45
    main = {(r['market'], r['side']): r['line'] for r in main_lines(rows)}
    assert main[('SPREAD', 'home')] == -main[('SPREAD', 'away')]
    assert main[('TOTAL', 'over')] == main[('TOTAL', 'under')] == 220.5
    assert {m for m, _ in main} == {'ML', 'SPREAD', 'TOTAL', 'HOME_TOTAL', 'AWAY_TOTAL'}


def test_normalize_names():
    assert normalize('Jackson Jr., Jaren') == normalize('Jaren Jackson Jr.') == 'jaren jackson'
    assert normalize('Nikola Jokić') == 'nikola jokic'
    assert normalize("De'Aaron Fox") == 'deaaron fox'
    assert normalize('Shai Gilgeous-Alexander') == 'shai gilgeous alexander'


def test_name_resolver_prefers_team_and_initial_fallback():
    logs = pd.DataFrame({
        'player_id_ESPN': [1, 2, 3, 4],
        'player_display_name': ['Jalen Williams', 'Jalen Williams', 'Nicolas Claxton', 'Derrick Jones Jr.'],
        'team': ['okc', 'por', 'bkn', 'lac'],
        'Date': pd.to_datetime(['2026-10-10'] * 4)})
    r = NameResolver(logs)
    assert r.resolve('Jalen Williams', 'okc') == 1
    assert r.resolve('Williams, Jalen', ['por', 'lal']) == 2
    assert r.resolve('Jalen Williams') is None           # ambiguous without a team
    assert r.resolve('Nic Claxton', 'bkn') == 3
    assert r.resolve('Derrick Jones', 'lac') == 4
    assert r.resolve('Nobody Here', 'lac') is None


def test_main_lines_keep_moneyline_after_pandas_round_trip(event):
    rows = pd.DataFrame(event_game_odds(event)).to_dict('records')     # moneyline line None -> NaN
    assert {r['side'] for r in main_lines(rows) if r['market'] == 'ML'} == {'home', 'away'}


@pytest.mark.slow
def test_bet_assessment_needs_no_network_until_asked(monkeypatch):
    import socket

    def no_network(*args, **kwargs):
        raise AssertionError("the network was used")
    monkeypatch.setattr(socket.socket, 'connect', no_network)
    import importlib
    import bet_analyst
    importlib.reload(bet_analyst)                               # importing it used to fetch RotoWire
    assessment = bet_analyst.BetAssessment([], doubtful_players=[{'team': 'bos', 'name': 'A Player'}])
    assert assessment._doubtful_players == [{'team': 'bos', 'name': 'A Player'}]


def test_a_snapshot_with_columns_added_later_reads_without_a_dtype_warning(tmp_path):
    """Rows saved before a column existed leave it empty, newer rows hold text: read in chunks, pandas warned
    (DtypeWarning) on every page load."""
    import warnings

    import pandas as pd

    from espn_scraper.storage import read_snapshot
    n = 300_000
    path = tmp_path / 'superbet_props.csv'
    pd.DataFrame({'line': [20.5] * n, 'decision': [None] * (n - 10) + ['NIE_OBSTAWIAJ'] * 10}).to_csv(path, index=False)
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        df = read_snapshot(path)
    assert df['decision'].dropna().tolist() == ['NIE_OBSTAWIAJ'] * 10


def test_display_name_turns_last_first_into_first_last():
    from name_resolver import display_name
    assert display_name("Acuff, Darius") == "Darius Acuff"
    assert display_name("Jaquez Jr., Jaime") == "Jaime Jaquez Jr."
    assert display_name("Jackson, Jr., Jaren") == "Jaren Jackson Jr."
    assert display_name("Stephon Castle") == "Stephon Castle"
    assert display_name(None) is None


def test_read_snapshot_shows_superbet_names_as_first_last(tmp_path):
    import pandas as pd
    from espn_scraper.storage import read_snapshot
    path = tmp_path / "superbet_props.csv"
    pd.DataFrame({'name': ["White, Coby", "Reed Sheppard"], 'name_ESPN': ["CobyWhite", "ReedSheppard"]}) \
        .to_csv(path, index=False)
    df = read_snapshot(str(path))
    assert df['name'].tolist() == ["Coby White", "Reed Sheppard"]
    assert df['name_ESPN'].tolist() == ["CobyWhite", "ReedSheppard"]
