"""Builders of the app's frames for tests, with the columns the real files have. Each takes keyword overrides
(`prop_line(line=21.5)`) and the plural ones a list of rows; defaults describe one NYK @ BOS game on Oct 22 2026
(19:30 ET), a player 'A Player' (ESPN id 7) with one 25-point game.

    from tests.factories import prop_line, props, log, logs, game, games, lineup, lineups, prop_quote, game_quote

New tests use these instead of a file's own _logs/_games/_snap; old ones move over when touched anyway.
"""
from typing import Dict, Iterable, Optional

import pandas as pd

TIP = '2026-10-22T23:30:00Z'                    # 19:30 ET
FETCHED = '2026-10-22T22:30:00Z'                # T-60
DAY = '2026-10-22'


def _frame(rows: Optional[Iterable[Dict]], one) -> pd.DataFrame:
    return pd.DataFrame(list(rows) if rows is not None else [one()])


def prop_line(**kw) -> Dict:
    """One row of a superbet_props snapshot: a Superbet line with the model's pick."""
    return {'fetched_at': FETCHED, 'name': 'A Player', 'name_ESPN': 'A Player', 'home': 'bos', 'away': 'ny',
            'bet_type': 'PTS', 'line': 20.5, 'event_id': 1, 'start_time': TIP, 'over_odds': 1.9, 'under_odds': 1.9,
            'player_id_ESPN': 7, 'pick': 'Over', 'model_pct': 55.0, 'edge_pp': 2.4, 'edge_low': -3.0} | kw


def props(rows: Optional[Iterable[Dict]] = None) -> pd.DataFrame:
    return _frame(rows, prop_line)


def log(pid: int = 7, day: str = DAY, **kw) -> Dict:
    """One player game of the ESPN game logs (player_gamelogs), as loaders.prepare_logs leaves it."""
    return {'player_id_ESPN': pid, 'player_name_ESPN': 'A Player' if pid == 7 else f'Player {pid}',
            'Date': pd.Timestamp(day), 'season_id': 2026, 'season_type': 'regular', 'game_id': f'{pid}-{day}',
            'team': 'ny', 'OPP': 'BOS', 'MIN': 32.0, 'PTS': 25, 'REB': 6, 'AST': 3, 'position': 'G',
            'position_group': 'G'} | kw


def logs(rows: Optional[Iterable[Dict]] = None) -> pd.DataFrame:
    return _frame(rows, log)


def game(day: str = DAY, home: str = 'bos', away: str = 'ny', **kw) -> Dict:
    """One row of games.csv."""
    return {'game_id': f'{day}-{away}-{home}', 'date': pd.Timestamp(day), 'season_id': 2026, 'season_type': 'regular',
            'home': home, 'away': away, 'home_score': 110, 'away_score': 104} | kw


def games(rows: Optional[Iterable[Dict]] = None) -> pd.DataFrame:
    return _frame(rows, game)


def lineup(name: str = 'A Player', team: str = 'ny', **kw) -> Dict:
    """One RotoWire row (daily_snapshot.LINEUP_COLUMNS); a starter unless role/play_pct/injury say otherwise."""
    return {'game_date': DAY, 'tip_et': '7:30 PM ET', 'away': 'ny', 'home': 'bos', 'team': team,
            'side': 'away' if team == 'ny' else 'home', 'lineup_status': 'expected', 'role': 'starter', 'pos': 'PG',
            'name': name, 'rotowire_id': '1', 'play_pct': 100, 'injury': ''} | kw


def lineups(rows: Optional[Iterable[Dict]] = None) -> pd.DataFrame:
    return _frame(rows, lineup)


def prop_quote(**kw) -> Dict:
    """One row of superbet_prop_quotes (fetch_loop.PROP_QUOTE_COLUMNS): a line's price at one scheduled fetch."""
    return {'fetched_at': FETCHED, 'event_id': 1, 'name_ESPN': 'A Player', 'bet_type': 'PTS', 'line': 20.5,
            'over_odds': 1.9, 'under_odds': 1.9} | kw


def game_quote(**kw) -> Dict:
    """One row of superbet_game_quotes (fetch_loop.GAME_QUOTE_COLUMNS)."""
    return {'fetched_at': FETCHED, 'event_id': 1, 'market': 'moneyline', 'side': 'home', 'line': 0.0,
            'odds': 1.6} | kw
