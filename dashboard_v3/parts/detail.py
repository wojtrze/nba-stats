"""The Bet detail page's content, without Streamlit (tested in test_detail.py): the model's inputs in words, the bet
saved when the user records one, the movement of the market tonight and the player's recent results.

The page explains before it researches: decision (the card), why (the inputs and every reason in full), the
distribution, what would change it (sensitivity from the existing what-if), how the market moved, then history."""
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from i18n import t
from nba_core.pricing_contract import DECISION_PROFILE

RECENT = 15


def _known(v) -> bool:
    return v is not None and not (isinstance(v, float) and np.isnan(v)) and v is not pd.NA


def model_inputs(row, lang: str) -> List[Dict]:
    """What the projection is built from, each {'label', 'value', 'note'}: expected minutes × rate per minute =
    base, plus the lineup adjustment = the projection the distribution is centred on; then the context shown but
    not added (pace and matchup factors) and the sample."""
    out = []

    def add(key, value, note=''):
        if value is not None:
            out.append({'label': t(f'v3.in.{key}', lang), 'value': value, 'note': note})

    stat = row.get('bet_type')
    if _known(row.get('proj min')):
        role = {True: 'starter', False: 'bench'}.get(row.get('starter'), 'any')
        add('minutes', f"{row['proj min']:.1f}", t(f'v3.in.role.{role}', lang))
    if _known(row.get('rate')):
        from dashboard_v3.parts.bet_card import stat_word
        add('rate', f"{row['rate']:.3f}", t('v3.in.rate_note', lang, stat=stat_word(stat, lang)))
    if _known(row.get('base')):
        add('base', f"{row['base']:.1f}", t('v3.in.base_note', lang))
    if _known(row.get('lineup adj')):
        add('lineup', f"{row['lineup adj']:+.1f}", t('v3.in.lineup_note', lang))
    if _known(row.get('proj avg')):
        add('projection', f"{row['proj avg']:.1f}", t('v3.in.projection_note', lang, line=f"{row['line']:g}"))
    for key in ('pace factor', 'matchup factor'):
        if _known(row.get(key)):
            add(key.split()[0], f"{row[key]:.2f}", t('v3.in.shown_only', lang))
    if _known(row.get('games')):
        add('games', f"{int(row['games'])}", t('v3.in.games_note', lang, avg=row.get('avg', np.nan)))
    return out


def bet_record(record, exec_line: float, exec_odds: float, stake: float, now) -> Dict:
    """The my_bets.csv row for a bet placed on this evaluation (bets.BET_FIELDS): the recommendation's price
    (rec_*) and the price actually taken (exec_*) apart; line / odds are the execution's (what settles)."""
    return {'kind': 'prop', 'event_id': record['event_id'], 'start_time': record['start_time'],
            'home': record['home'], 'away': record['away'], 'name': record['name'], 'name_ESPN': record.get('name_ESPN', record['name']),
            'player_id_ESPN': record['player_id'], 'bet_type': record['bet_type'], 'market': '',
            'side': record['side'], 'team': record['team'], 'line': float(exec_line), 'odds': float(exec_odds),
            'stake': float(stake), 'model_pct': 100 * record['p_win'], 'edge_pp': record['margin_pp'],
            'edge_low': np.nan, 'evaluation_id': record['evaluation_id'], 'rec_line': record['line'],
            'rec_odds': record['odds_side'], 'exec_line': float(exec_line), 'exec_odds': float(exec_odds),
            'exec_at': pd.Timestamp(now).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'cost_profile': record.get('cost_profile', DECISION_PROFILE)}


def market_moves(evaluations: pd.DataFrame, market_id: str) -> pd.DataFrame:
    """This market's evaluations tonight in time order: when, line, side, odds, our chance, break-even, expected
    return and its tier (each row is a new evaluation: something moved)."""
    cols = ['fetched_at', 'line', 'side', 'odds_side', 'p_win', 'break_even_pct', 'ev_net_100', 'tier',
            'lineup_role']
    if evaluations is None or evaluations.empty:
        return pd.DataFrame(columns=cols)
    part = evaluations[evaluations['market_id'] == market_id].sort_values('fetched_at', kind='stable')
    return part.reindex(columns=cols).reset_index(drop=True)


def recent_games(games: pd.DataFrame, stat: str, line: float, side: str, n: int = RECENT) -> pd.DataFrame:
    """The player's last n games (oldest first): date, opponent, minutes, the stat, and whether the side won
    (win / loss / push) at tonight's line."""
    cols = ['Date', 'OPP', 'MIN', stat, 'result']
    if games.empty or stat not in games:
        return pd.DataFrame(columns=cols)
    g = games.sort_values('Date').tail(n).copy()
    margin = (g[stat] - line) * (1 if side == 'Over' else -1)
    g['result'] = np.select([margin > 0, margin < 0], ['win', 'loss'], 'push')
    return g.reindex(columns=cols).reset_index(drop=True)


def won_share(recent: pd.DataFrame) -> Optional[float]:
    decided = recent[recent['result'] != 'push']
    return None if decided.empty else float((decided['result'] == 'win').mean())
