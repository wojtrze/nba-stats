"""Contract tests: the app's parsers on the newest real recording of each source (tests/fixtures/*_<date>.*, made by
scripts/record_fixtures.py). They check what must hold on any day's page, not that day's values (tests/test_feeds.py
pins those for the 20.10 pages), so re-recording after a site change keeps them meaningful: a failure means the
site's format moved away from what the parsers read. Run with: python -m pytest tests -m contract"""
import glob
import gzip
import json
import os

import pandas as pd
import pytest

from tests.factories import lineup

pytestmark = pytest.mark.contract

FIXTURES = os.path.join(os.path.dirname(__file__), 'fixtures')
ESPN_TEAMS = {'atl', 'bkn', 'bos', 'cha', 'chi', 'cle', 'dal', 'den', 'det', 'gs', 'hou', 'ind', 'lac', 'lal', 'mem',
              'mia', 'mil', 'min', 'no', 'ny', 'okc', 'orl', 'phi', 'phx', 'por', 'sa', 'sac', 'tor', 'utah', 'wsh'}


def _newest(pattern: str) -> str:
    found = sorted(glob.glob(os.path.join(FIXTURES, pattern)))
    assert found, f"no recording {pattern}: run python scripts/record_fixtures.py"
    return found[-1]


def _json(pattern):
    with gzip.open(_newest(pattern), 'rt', encoding='utf-8') as f:
        return json.load(f)


# --- ESPN game summaries (espn_scraper.boxscore) ---

@pytest.fixture(scope='module')
def final():
    return _json('espn_summary_final_*.json.gz')


def test_espn_a_final_game_parses_into_the_stored_columns(final):
    from espn_scraper.boxscore import is_final, parse_summary
    assert is_final(final)
    game, players = parse_summary(final)
    assert {game['home'], game['away']} <= ESPN_TEAMS and game['home'] != game['away']
    stored_games = set(pd.read_csv(os.path.join('data', '2026', 'games.csv'), nrows=0).columns) \
        if os.path.exists(os.path.join('data', '2026', 'games.csv')) else set(game)
    assert stored_games <= set(game) | {'scraped_at'}
    frame = pd.DataFrame(players)
    assert frame['player_id_ESPN'].notna().all() and frame['player_name_ESPN'].str.len().gt(0).all()
    assert set(frame['team']) == {game['home'], game['away']}
    assert frame['MIN'].between(0, 65).all() and frame['PTS'].ge(0).all()


def test_espn_player_points_add_up_to_the_score(final):
    from espn_scraper.boxscore import parse_summary
    game, players = parse_summary(final)
    pts = pd.DataFrame(players).groupby('team')['PTS'].sum()
    assert pts[game['home']] == game['home_score'] and pts[game['away']] == game['away_score']
    # and the team box agrees with its players on made field goals
    fgm = pd.DataFrame(players).groupby('team')['FGM'].sum()
    assert fgm[game['home']] == game['home_FGM'] and fgm[game['away']] == game['away_FGM']


def test_espn_a_game_not_played_yet_is_not_final():
    from espn_scraper.boxscore import game_date_eastern, is_final
    upcoming = _json('espn_summary_not_final_*.json.gz')
    assert not is_final(upcoming)
    assert len(game_date_eastern(upcoming)) == 10                     # still dated, so the scraper can wait for it


# --- Superbet event (superbet_fetcher) ---

@pytest.fixture(scope='module')
def event():
    return _json('superbet_event_*.json.gz')


def test_superbet_props_come_in_over_under_pairs_with_real_prices(event):
    from superbet_fetcher import PLAYER_MARKETS, event_props
    props = pd.DataFrame(event_props(event))
    assert len(props) and set(props['bet_type']) <= set(PLAYER_MARKETS.values())
    assert {props['home'].iloc[0], props['away'].iloc[0]} <= ESPN_TEAMS
    assert props['odds'].between(1.01, 50).all() and (props['line'] % 0.5 == 0).all()
    sides = props.groupby(['name_ESPN', 'bet_type', 'line'])['over_under'].apply(set)
    assert (sides == {'Over', 'Under'}).mean() > 0.95                 # nearly every line offers both sides
    assert props['name_ESPN'].str.fullmatch(r"[A-Za-z.'\-]+").all()   # no spaces, commas or accents left


def test_superbet_game_odds_have_one_main_line_per_market_side(event):
    from superbet_fetcher import event_game_odds, main_lines
    rows = event_game_odds(event)
    assert {r['market'] for r in rows} >= {'ML', 'SPREAD', 'TOTAL'}
    main = main_lines(rows)
    keys = [(r['market'], r['side']) for r in main]
    assert len(keys) == len(set(keys)) and ('ML', 'home') in keys and ('TOTAL', 'over') in keys
    lines = {k: r['line'] for k, r in zip(keys, main)}
    assert lines[('SPREAD', 'home')] == -lines[('SPREAD', 'away')]


def test_superbet_names_match_the_espn_players_of_their_teams(event):
    """The name matching the snapshot relies on: every Superbet player of tonight's teams found among the ESPN
    players (skipped without the stored game logs)."""
    from superbet_fetcher import event_props
    path = os.path.join('data', '2026', 'player_gamelogs.csv')
    if not os.path.exists(path):
        pytest.skip("no stored game logs")
    from name_resolver import NameResolver
    logs = pd.read_csv(path, usecols=['player_id_ESPN', 'player_display_name', 'team', 'Date'])
    props = pd.DataFrame(event_props(event)).drop_duplicates('name_ESPN')
    resolver = NameResolver(logs)
    found = [resolver.resolve(n, team=(props['home'].iloc[0], props['away'].iloc[0])) for n in props['name']]
    assert sum(f is not None for f in found) / len(found) > 0.9


# --- RotoWire lineups (lineup_fetcher) and their change summary (daily_snapshot.lineup_changes) ---

@pytest.fixture(scope='module')
def rotowire_page():
    with gzip.open(_newest('rotowire_lineups_*.html.gz'), 'rt', encoding='utf-8') as f:
        return f.read()


def test_rotowire_every_team_has_five_starters_and_known_codes(rotowire_page):
    from daily_snapshot import LINEUP_COLUMNS
    from lineup_fetcher import parse_lineups
    rows = pd.DataFrame(parse_lineups(rotowire_page))
    assert len(rows) and set(LINEUP_COLUMNS) <= set(rows.columns)
    assert set(rows['team']) <= ESPN_TEAMS and set(rows['home']) | set(rows['away']) <= ESPN_TEAMS
    assert (rows[rows['role'] == 'starter'].groupby('team').size() == 5).all()
    assert set(rows['play_pct'].dropna()) <= {0, 25, 50, 75, 100}
    assert set(rows['lineup_status']) <= {'expected', 'confirmed'}
    assert rows['game_date'].nunique() == 1


def _doubled(rotowire_page):
    """Players RotoWire lists twice: in the lineup and among those who may not play (29.11: Gobert, Zion)."""
    from lineup_fetcher import parse_lineups
    rows = pd.DataFrame(parse_lineups(rotowire_page))
    return rows[rows.duplicated(['team', 'name'], keep=False)]


def test_a_doubled_starters_injury_news_is_in_the_change_text(rotowire_page):
    """The run log said 'Josh Hart (NY): starter → starter' on 29.11 when his chance went from 100% to 50%."""
    from daily_snapshot import lineup_changes
    from lineup_fetcher import parse_lineups
    rows = pd.DataFrame(parse_lineups(rotowire_page))
    doubled = _doubled(rotowire_page)
    if doubled.empty:
        pytest.skip("nobody listed twice on this recording")
    name = doubled['name'].iloc[0]
    before = rows.copy()
    before.loc[before['name'] == name, ['play_pct', 'injury']] = [100, '']
    changes = [c for c in lineup_changes(before, rows) if c.startswith(name)]
    assert len(changes) == 1 and not changes[0].endswith('starter → starter')
    pct = int(doubled['play_pct'].iloc[0])
    assert changes[0].endswith(f"starter → starter, {doubled['injury'].iloc[0]} {pct}%")


def test_a_position_only_change_names_the_positions():
    from daily_snapshot import lineup_changes
    old, new = pd.DataFrame([lineup(pos='SF')]), pd.DataFrame([lineup(pos='PF')])
    assert lineup_changes(old, new) == ["A Player (NY): starter SF → starter PF"]
