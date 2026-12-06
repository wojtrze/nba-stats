"""What dashboard v3 saw, kept: immutable evaluations, the user's reviews, and what changed since each of them.

Three stores, all persisted (a restart of the dashboard loses nothing):

  v3_evaluations  (data/<season>/v3_evaluations/<UTC day>.parquet, append-only)
      one row per evaluation of a market: the candidate as nba_core.selection.select left it, its offer, every
      pricing_contract number, its tier and rejection, the source times and the versions that priced it.
      evaluation_id is a fingerprint of the market, its line, both odds, the player's RotoWire role, the projection,
      the model version, the calibration and the cost profile: a page rerun on the same inputs writes nothing
      (unless its tier or rejection changed, then the same evaluation is written again with the new tier),
      and any change of line, odds, lineup or model inputs is a new evaluation, recomputed, never carried over.
      Nothing is written in analysis mode (a cost profile other than pricing_contract.DECISION_PROFILE).
  v3_reviews      (data/<season>/v3_reviews/, append-only)
      the user's "Mark reviewed": one row per market on screen, with the evaluation they saw.
  my_bets.csv     (bets.py) placed bets only, with the recommendation price and the execution price apart.

changes() compares each current candidate with three reference points: its first evaluation tonight, the user's
last review of it, and the bet placed on it. sources_status() says how fresh the odds, the lineups, the model and
the stats are, each on its own.
"""
import hashlib
import json
from typing import Dict, Optional

import numpy as np
import pandas as pd

from espn_scraper import CURRENT_SEASON
from espn_scraper.storage import append_snapshot, dataset_lock, load_snapshot
from nba_core.freshness import MAX_LIVE_AGE, stats_status
from nba_core.pricing_contract import DECISION_PROFILE

EVALUATIONS, REVIEWS = 'v3_evaluations', 'v3_reviews'
FIRST, REVIEW, BET = 'since_first', 'since_review', 'since_bet'
CURRENT, CHANGED, STALE = 'current', 'changed', 'stale'
# a team's pick whose line Superbet pulled before tip-off (only ever in the store, never a select() rejection)
WITHDRAWN = 'withdrawn'
PICK_TIERS, REJECTED_TIER = ('qualifies', 'watchlist'), 'rejected'
# what an evaluation is a function of; any change is a new evaluation
FINGERPRINT = ['market_id', 'line', 'over_odds', 'under_odds', 'RotoWire', 'proj avg', 'model_version',
               'calibration_id', 'cost_profile']
EVALUATION_COLUMNS = [
    'fetched_at', 'evaluation_id', 'market_id', 'night', 'event_id', 'start_time', 'home', 'away', 'team',
    'player_id', 'name', 'bet_type', 'line', 'side', 'odds_side', 'over_odds', 'under_odds', 'p_win', 'p_push',
    'p_lose', 'market_nv_pct', 'break_even_pct', 'margin_pp', 'ev_net_100', 'cost_profile', 'alpha', 'ev_positive',
    'qualifies', 'tier', 'rank', 'rejection', 'rejection_values', 'lineup_role', 'proj_avg', 'odds_fetched_at',
    'lineup_fetched_at', 'stats_through', 'model_version', 'calibration_id', 'name_ESPN']
REVIEW_COLUMNS = ['fetched_at', 'market_id', 'evaluation_id', 'line', 'side', 'odds_side', 'lineup_role', 'p_win',
                  'ev_net_100']


def _iso(when) -> Optional[str]:
    if when is None or (not isinstance(when, str) and pd.isna(when)):
        return None
    t = pd.Timestamp(when)
    t = t.tz_localize('UTC') if t.tzinfo is None else t.tz_convert('UTC')
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


def _plain(v):
    """A JSON-safe value: NaN / NA -> None, numpy numbers -> Python."""
    if v is None or (not isinstance(v, (str, dict, list)) and pd.isna(v)):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return float(v)
    return v


def evaluation_id(row, versions: Dict) -> str:
    """The fingerprint of one evaluation: FINGERPRINT's values (from the row, else `versions`), hashed."""
    values = [_plain(row.get(k, versions.get(k))) for k in FINGERPRINT]
    return hashlib.sha1(json.dumps(values, sort_keys=True, default=str).encode()).hexdigest()[:16]


def evaluation_records(candidates: pd.DataFrame, evaluated_at, sources: Dict) -> pd.DataFrame:
    """The EVALUATION_COLUMNS rows of select()'s candidates. sources: odds_fetched_at, lineup_fetched_at,
    stats_through, model_version, calibration_id (cost_profile comes from each candidate)."""
    if candidates.empty:
        return pd.DataFrame(columns=EVALUATION_COLUMNS)
    from nightly import et_night
    c = candidates
    versions = {'model_version': sources.get('model_version'), 'calibration_id': sources.get('calibration_id')}
    out = pd.DataFrame({
        'fetched_at': _iso(evaluated_at),
        'evaluation_id': [evaluation_id(r, versions) for _, r in c.iterrows()],
        'market_id': c['market_id'],
        'night': et_night(c['start_time']).dt.strftime('%Y-%m-%d') if 'start_time' in c else None,
        'event_id': c['event_id'], 'start_time': c.get('start_time'), 'home': c.get('home'), 'away': c.get('away'),
        'team': c['team'], 'player_id': c['player_id'], 'name': c['name'], 'bet_type': c['bet_type'],
        'line': c['line'], 'side': c['side'], 'odds_side': c['side odds'], 'over_odds': c.get('over_odds'),
        'under_odds': c.get('under_odds'), 'p_win': c['p_win'], 'p_push': c['p_push'], 'p_lose': c['p_lose'],
        'market_nv_pct': c.get('market over %'), 'break_even_pct': c['break_even_pct'],
        'margin_pp': c['margin_pp'], 'ev_net_100': c['ev_net_100'], 'cost_profile': c['cost_profile'],
        'alpha': c['alpha'], 'ev_positive': c['ev_positive'], 'qualifies': c['qualifies'], 'tier': c['tier'],
        'rank': c['rank'], 'rejection': c['rejection'],
        'rejection_values': [json.dumps({k: _plain(v) for k, v in (r or {}).items()}, default=str)
                             for r in c['rejection_values']],
        'lineup_role': c.get('RotoWire'), 'proj_avg': c.get('proj avg'),
        'odds_fetched_at': _iso(sources.get('odds_fetched_at')),
        'lineup_fetched_at': _iso(sources.get('lineup_fetched_at')),
        'stats_through': sources.get('stats_through'), **versions,
        'name_ESPN': c['name_ESPN'] if 'name_ESPN' in c else c['name']}, index=c.index)
    # the market price of the evaluated side, margin-free
    if 'market over %' in c:
        out['market_nv_pct'] = np.where(c['side'] == 'Over', c['market over %'], 100 - c['market over %'])
    return out.reindex(columns=EVALUATION_COLUMNS).reset_index(drop=True)


def load(name: str, night: Optional[str] = None, season: int = CURRENT_SEASON) -> pd.DataFrame:
    """A store's rows (EVALUATIONS or REVIEWS), oldest first; with `night` ('YYYY-MM-DD', ET), only the files that
    can hold it (load_snapshot's `since`); evaluations are then cut to that night."""
    df = load_snapshot(name, season, since=night, display_names=False)
    if night is not None and name == EVALUATIONS and len(df):
        df = df[df['night'] == night]
    return df.reset_index(drop=True)


def write_evaluations(records: pd.DataFrame, season: int = CURRENT_SEASON) -> int:
    """Append what the page shows that the store doesn't say yet, so a market's last saved row is always what the
    page last showed (idempotent: a rerun writes nothing):

      - a record whose evaluation differs from its market's last saved row, or whose tier or rejection does (a
        tier can change while the market's own inputs don't: a teammate's line moves and becomes the team's pick,
        odds turn stale); an offer that moves away and back is written again, since the last row was the other one;
      - a WITHDRAWN row for a market whose last saved row was a team's pick (qualifies / watchlist) and that is
        missing from these records while its game still is (Superbet pulled the line): a copy of that row, rejected.

    Records priced under another cost profile than DECISION_PROFILE (analysis mode) are never written. Returns rows
    written."""
    if records.empty:
        return 0
    records = records[records['cost_profile'] == DECISION_PROFILE].drop_duplicates('market_id', keep='last')
    if records.empty:
        return 0
    nights = sorted(records['night'].dropna().unique())
    with dataset_lock(EVALUATIONS, season):
        saved = load_snapshot(EVALUATIONS, season, since=nights[0] if nights else None, display_names=False)
        saved = saved[saved['night'].isin(nights)] if len(saved) else saved
        state = lambda df: (df['evaluation_id'].astype(str) + '|' + df['tier'].fillna('').astype(str) + '|'  # noqa: E731
                            + df['rejection'].fillna('').astype(str))
        last = saved.drop_duplicates('market_id', keep='last').set_index('market_id') if len(saved)             else pd.DataFrame(columns=['tier', 'event_id'])
        was = state(last) if len(last) else pd.Series(dtype=object)
        new = records[records['market_id'].map(was).ne(state(records).values)]
        gone = last[last['tier'].isin(PICK_TIERS) & ~last.index.isin(records['market_id'])
                    & last['event_id'].astype(str).isin(records['event_id'].astype(str))] if len(last) else last
        if len(gone):
            gone = gone.reset_index().assign(fetched_at=records['fetched_at'].iloc[0], tier=REJECTED_TIER,
                                             rejection=WITHDRAWN, qualifies=False, rank=pd.NA,
                                             rejection_values='{}')
            new = pd.concat([new, gone.reindex(columns=EVALUATION_COLUMNS)], ignore_index=True)
        return append_snapshot(EVALUATIONS, new, season) if len(new) else 0


def write_review(shown: pd.DataFrame, reviewed_at, season: int = CURRENT_SEASON) -> int:
    """The user reviewed these evaluations (rows of evaluation_records): one REVIEW_COLUMNS row per market."""
    if shown.empty:
        return 0
    rows = shown.drop_duplicates('market_id', keep='last').assign(fetched_at=_iso(reviewed_at))
    return append_snapshot(REVIEWS, rows.reindex(columns=REVIEW_COLUMNS), season)


def _reference(frame: pd.DataFrame, keep: str) -> pd.DataFrame:
    """One row per market_id of an ordered frame: its first or last."""
    if frame is None or frame.empty:
        return pd.DataFrame(columns=['market_id'])
    return frame.drop_duplicates('market_id', keep=keep).set_index('market_id')


def _moves(was, now) -> Dict:
    """{field: (was, is)} for the fields that moved between two offers (line, side, odds, lineup role)."""
    out = {}
    for field in ('line', 'side', 'odds_side', 'lineup_role'):
        # a bet saved without the evaluation it followed doesn't know the lineup then: no lineup comparison
        if field == 'lineup_role' and was.get('lineup_known') is False:
            continue
        # empty text and missing are the same (Parquet reads '' back as missing)
        a, b = (None if v == '' else v for v in (_plain(was.get(field)), _plain(now.get(field))))
        if a is None and b is None:
            continue
        if isinstance(a, float) and isinstance(b, float):
            if abs(a - b) <= 1e-9:
                continue
        elif a == b:
            continue
        out['odds' if field == 'odds_side' else 'lineup' if field == 'lineup_role' else field] = (a, b)
    return out


def bet_references(bets: pd.DataFrame) -> pd.DataFrame:
    """Placed prop bets as references by market_id: the execution price (exec_line / exec_odds) when recorded, else
    the recommendation's (rec_line / rec_odds), else the saved line / odds. The latest bet of a market wins."""
    if bets is None or bets.empty:
        return pd.DataFrame(columns=['market_id'])
    b = bets[bets['kind'] == 'prop'].copy()
    if b.empty:
        return pd.DataFrame(columns=['market_id'])
    pick = lambda *cols: b[[c for c in cols if c in b]].bfill(axis=1).iloc[:, 0]  # noqa: E731
    b['market_id'] = 'P:' + b['event_id'].astype(str) + ':' + b['player_id_ESPN'].astype('Int64').astype(str) \
        + ':' + b['bet_type'].astype(str)
    b['line'] = pick('exec_line', 'rec_line', 'line')
    b['odds_side'] = pick('exec_odds', 'rec_odds', 'odds')
    b['fetched_at'] = b['placed_at']
    return b.sort_values('placed_at', kind='stable')


def _with_lineup(refs: pd.DataFrame, evaluations: pd.DataFrame) -> pd.DataFrame:
    """Bet references with the RotoWire role of the evaluation each bet followed (my_bets.csv doesn't keep it);
    lineup_known is False where that evaluation isn't saved."""
    if refs.empty:
        return refs
    roles = (evaluations.drop_duplicates('evaluation_id', keep='last').set_index('evaluation_id')['lineup_role']
             if evaluations is not None and len(evaluations) else pd.Series(dtype=object))
    ids = refs['evaluation_id'] if 'evaluation_id' in refs else pd.Series(None, index=refs.index, dtype=object)
    return refs.assign(lineup_role=ids.map(roles), lineup_known=ids.isin(roles.index).astype(object))


def changes(current: pd.DataFrame, evaluations: pd.DataFrame, reviews: Optional[pd.DataFrame] = None,
            bets: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    """Per current evaluation (rows of evaluation_records): FIRST / REVIEW / BET, each {field: (was, is)} of what
    moved since that reference (empty dict = nothing moved, None = no such reference), the reference times
    (first_at, reviewed_at, bet_at) and `freshness`: STALE when its odds failed the freshness gate, CHANGED when
    something moved since the last review (since the first evaluation before any review), else CURRENT."""
    first = _reference(evaluations, 'first')
    review = _reference(reviews, 'last')
    bet = _reference(_with_lineup(bet_references(bets), evaluations) if bets is not None else None, 'last')
    rows = []
    for _, now in current.iterrows():
        m = now['market_id']
        out = {'market_id': m, 'evaluation_id': now['evaluation_id']}
        for key, ref, at in ((FIRST, first, 'first_at'), (REVIEW, review, 'reviewed_at'), (BET, bet, 'bet_at')):
            if m in ref.index:
                was = ref.loc[m]
                out[key], out[at] = _moves(was, now), was.get('fetched_at')
            else:
                out[key], out[at] = None, None
        moved = out[REVIEW] if out[REVIEW] is not None else out[FIRST]
        out['freshness'] = STALE if now.get('rejection') == 'stale_odds' else CHANGED if moved else CURRENT
        rows.append(out)
    return pd.DataFrame(rows, columns=['market_id', 'evaluation_id', FIRST, 'first_at', REVIEW, 'reviewed_at',
                                       BET, 'bet_at', 'freshness'])


def _age_level(at, now, limit) -> Dict:
    if at is None or (not isinstance(at, str) and pd.isna(at)):
        return {'level': 'missing', 'at': None, 'age_min': None}
    t = pd.Timestamp(at)
    t = t.tz_localize('UTC') if t.tzinfo is None else t.tz_convert('UTC')
    age = pd.Timestamp(now).tz_convert('UTC') - t
    return {'level': 'ok' if age <= limit else 'stale', 'at': _iso(t), 'age_min': int(age.total_seconds() // 60)}


def sources_status(now, odds_fetched_at=None, lineup_fetched_at=None, stats_through: Optional[str] = None,
                   evaluated_with: Optional[Dict] = None, current: Optional[Dict] = None) -> Dict[str, Dict]:
    """Each source on its own: {'odds', 'lineups', 'model', 'stats'} -> {'level': ok / stale / missing, ...}.
    odds and lineups: older than freshness.MAX_LIVE_AGE is stale; stats: complete through last ET night
    (freshness.stats_status); model: the evaluation's model_version and calibration_id against the current ones."""
    now = pd.Timestamp(now)
    now = now.tz_localize('UTC') if now.tzinfo is None else now
    model = {'level': 'missing', 'evaluated_with': evaluated_with, 'current': current}
    if evaluated_with and current:
        same = all(evaluated_with.get(k) == current.get(k) for k in ('model_version', 'calibration_id'))
        model['level'] = 'ok' if same else 'stale'
    stats = stats_status(stats_through, now.to_pydatetime() if isinstance(now, pd.Timestamp) else now)
    return {'odds': _age_level(odds_fetched_at, now, MAX_LIVE_AGE),
            'lineups': _age_level(lineup_fetched_at, now, MAX_LIVE_AGE),
            'model': model, 'stats': {'level': stats['level'], 'through': stats_through}}
