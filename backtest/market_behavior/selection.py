"""Picking winners: at most one pick per game per model and odds band, each band a scenario of its own.

Each game is decided at its own decision_at from its own confirming read, so a pick never sees a later game's
offers or any later price. The pool is both sides of every cohort line of the game that every model priced, and
doesn't depend on the outcome: a void stays a void (no replacement is drawn) and a pending game stays pending.
"""
from typing import Dict, List

import numpy as np
import pandas as pd

from metrics import break_even, side_profit

MODELS = ['b0', 'b1', 'b2', 'b3']


def in_band(odds: pd.Series, band: List[float], last: bool) -> pd.Series:
    lo, hi = band
    return (odds >= lo) & ((odds <= hi) if last else (odds < hi))


def sides(pred: pd.DataFrame, cohort: pd.DataFrame, models: List[str]) -> pd.DataFrame:
    """Both sides of each predicted line: side, odds, p_win per model, and the side's result (win / loss / void /
    NaN for pending or unresolved)."""
    t = pred.drop(columns=['over_odds', 'under_odds', 'status', 'over_won'], errors='ignore')
    t = t.merge(cohort[['event_id', 'name_ESPN', 'over_odds', 'under_odds', 'status', 'over_won']],
                on=['event_id', 'name_ESPN'], how='left')
    t = t.dropna(subset=[f'p_{m}' for m in models])
    parts = []
    for side in ('Over', 'Under'):
        over = side == 'Over'
        s = t[['event_id', 'game_id', 'night', 'segment', 'name_ESPN', 'player_id_ESPN', 'status']].copy()
        s['side'] = side
        s['odds'] = t['over_odds' if over else 'under_odds'].values
        for m in models:
            s[f'p_{m}'] = t[f'p_{m}'].values if over else 1 - t[f'p_{m}'].values
        won = t['over_won'] if over else 1 - t['over_won']
        s['result'] = np.where(t['status'] == 'void', 'void',
                               np.where(won == 1, 'win', np.where(won == 0, 'loss', None)))
        parts.append(s)
    return pd.concat(parts, ignore_index=True)


def pick(side_rows: pd.DataFrame, model: str, band: List[float], last: bool) -> pd.DataFrame:
    """One pick per game: the side in the band with the highest p_win; ties go to the higher odds, then the lower
    player id, then Over. Nothing about the result is used."""
    c = side_rows[in_band(side_rows['odds'], band, last)].copy()
    if c.empty:
        return c.assign(model=model, p_win=pd.Series(dtype=float))
    c['p_win'] = c[f'p_{model}']
    c['_pid'] = pd.to_numeric(c['player_id_ESPN'], errors='coerce')
    c['_side'] = (c['side'] == 'Under').astype(int)
    c = c.sort_values(['game_id', 'p_win', 'odds', '_pid', '_side'], ascending=[True, False, False, True, True],
                      kind='stable')
    return c.drop_duplicates('game_id', keep='first').drop(columns=['_pid', '_side']).assign(model=model)


def all_picks(side_rows: pd.DataFrame, models: List[str], cfg: Dict) -> pd.DataFrame:
    bands = cfg['odds_bands']
    out = []
    for i, band in enumerate(bands):
        for m in models:
            p = pick(side_rows, m, band, last=i == len(bands) - 1)
            out.append(p.assign(band=f"{band[0]:.2f}–{band[1]:.2f}"))
    picks = pd.concat(out, ignore_index=True)
    picks['profit_net'] = side_profit(picks['result'], picks['odds'], cfg['cost_profile'])
    picks['break_even_net'] = break_even(picks['odds'], cfg['cost_profile'])
    keep = ['band', 'model', 'segment', 'night', 'game_id', 'event_id', 'name_ESPN', 'player_id_ESPN', 'side',
            'odds', 'p_win', 'status', 'result', 'profit_net', 'break_even_net']
    return picks[keep].sort_values(['band', 'model', 'night', 'game_id'], kind='stable').reset_index(drop=True)


def games_in_pool(side_rows: pd.DataFrame, band: List[float], last: bool) -> int:
    return int(side_rows.loc[in_band(side_rows['odds'], band, last), 'game_id'].nunique())
