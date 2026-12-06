"""Frozen slates for dashboard v3's selection and state tests: priced lines (models.price_props + flag_props
columns) whose numbers come from nba_core.pricing_contract, so the money columns agree with each other.

Every scenario is a function returning (priced, context): context holds now, odds_fetched_at, lineups and
calibrated, the arguments nba_core.selection.select takes besides priced.

Two games tonight, Oct 22 2026: NY @ BOS (event 1, 23:30 UTC) and LAL @ GS (event 2, 02:00 UTC next day).
"""
from typing import Dict, List, Tuple

import pandas as pd

from nba_core.pricing_contract import economics

NOW = pd.Timestamp('2026-10-22T20:00:00Z')
FETCHED = pd.Timestamp('2026-10-22T19:30:00Z')
GAMES = {1: ('bos', 'ny', '2026-10-22T23:30:00Z'), 2: ('gs', 'lal', '2026-10-23T02:00:00Z')}
TEAMS = ('bos', 'ny', 'gs', 'lal')


def line(player_id: int, team: str, event_id: int, bet_type: str = 'PTS', p_win: float = 0.55, odds: float = 1.85,
         line_: float = 20.5, p_push: float = 0.0, side: str = 'Over', red_flag: str = '', rotowire: str = '',
         name: str = None) -> Dict:
    """One priced player line; its money columns from pricing_contract.economics."""
    home, away, tip = GAMES[event_id]
    m = economics(p_win, p_push, odds)
    return {'event_id': event_id, 'home': home, 'away': away, 'start_time': tip, 'player_id': player_id,
            'name': name or f"Player {player_id}", 'name_ESPN': name or f"Player {player_id}", 'team': team,
            'bet_type': bet_type, 'line': line_, 'side': side, 'side odds': odds, 'p win %': 100 * p_win,
            'p push %': 100 * p_push, 'break-even net %': m['break_even_pct'], 'edge net pp': m['margin_pp'],
            'ev net 100': m['ev_net_100'], 'red flag': red_flag, 'RotoWire': rotowire,
            'over_odds': odds if side == 'Over' else 1.9, 'under_odds': odds if side == 'Under' else 1.9,
            'proj avg': line_ + 1.0}


def lineups(teams=TEAMS) -> pd.DataFrame:
    return pd.DataFrame({'team': list(teams), 'fetched_at': FETCHED})


def _ctx(**kw) -> Dict:
    return {'now': NOW, 'odds_fetched_at': FETCHED, 'lineups': lineups(), 'calibrated': True} | kw


def _frame(rows: List[Dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)


def complete_no_bet() -> Tuple[pd.DataFrame, Dict]:
    """Every game evaluated; every line below break-even after tax (the usual night)."""
    return _frame([line(11, 'bos', 1, p_win=0.53), line(12, 'bos', 1, p_win=0.51, bet_type='REB', line_=7.5),
                   line(21, 'ny', 1, p_win=0.50), line(31, 'gs', 2, p_win=0.52), line(41, 'lal', 2, p_win=0.49)]), _ctx()


def with_qualifying() -> Tuple[pd.DataFrame, Dict]:
    """Player 11 (BOS) has a line with a positive expected return that clears a threshold of 1 pp."""
    rows = [line(11, 'bos', 1, p_win=0.62, odds=1.95), line(12, 'bos', 1, p_win=0.53),
            line(21, 'ny', 1, p_win=0.50), line(31, 'gs', 2, p_win=0.52), line(41, 'lal', 2, p_win=0.49)]
    return _frame(rows), _ctx(threshold=1.0)


def two_props_one_team() -> Tuple[pd.DataFrame, Dict]:
    """Two BOS players: the team keeps the one closer to break-even, the other is team_selection."""
    return _frame([line(11, 'bos', 1, p_win=0.53), line(12, 'bos', 1, p_win=0.55, bet_type='AST', line_=5.5),
                   line(21, 'ny', 1, p_win=0.50)]), _ctx(lineups=lineups(('bos', 'ny')))


def one_player_two_lines() -> Tuple[pd.DataFrame, Dict]:
    """Player 11's PTS and REB: the REB line has the higher expected return, PTS is a duplicate."""
    return _frame([line(11, 'bos', 1, p_win=0.52), line(11, 'bos', 1, p_win=0.56, bet_type='REB', line_=8.5),
                   line(21, 'ny', 1, p_win=0.50)]), _ctx(lineups=lineups(('bos', 'ny')))


def push_line() -> Tuple[pd.DataFrame, Dict]:
    """A whole-number line with a 7% push chance next to a half-point one."""
    return _frame([line(11, 'bos', 1, p_win=0.50, line_=20.0, p_push=0.07), line(21, 'ny', 1, p_win=0.50)]), \
        _ctx(lineups=lineups(('bos', 'ny')))


def partial() -> Tuple[pd.DataFrame, Dict]:
    """GS @ LAL has no RotoWire lineup yet, and one NY player is questionable: 1 of 2 games evaluated."""
    rows = [line(11, 'bos', 1, p_win=0.53), line(21, 'ny', 1, p_win=0.54, rotowire='Ques 50%'),
            line(22, 'ny', 1, p_win=0.50), line(31, 'gs', 2, p_win=0.52), line(41, 'lal', 2, p_win=0.49)]
    return _frame(rows), _ctx(lineups=lineups(('bos', 'ny')))


def stale_odds() -> Tuple[pd.DataFrame, Dict]:
    """The newest fetch is 4 h old: nothing can be evaluated."""
    return complete_no_bet()[0], _ctx(odds_fetched_at=NOW - pd.Timedelta(hours=4))


def unavailable() -> Tuple[pd.DataFrame, Dict]:
    """No calibration fitted for the current model."""
    return complete_no_bet()[0], _ctx(calibrated=False)


def started() -> Tuple[pd.DataFrame, Dict]:
    """NY @ BOS has tipped off; LAL @ GS is still to play."""
    now = pd.Timestamp('2026-10-23T00:00:00Z')
    return complete_no_bet()[0], _ctx(now=now, odds_fetched_at=now - pd.Timedelta(minutes=20))
