"""The Review page's and Home's last-night words and tables, without Streamlit (tested in test_lookback.py). The
numbers come from nba_core.review; this only says them in the page's language."""
from typing import Dict, List

import numpy as np
import pandas as pd

from i18n import t
from nba_core import review

from dashboard_v3.parts.bet_card import side_word, stat_word


def lines_record(lines: pd.DataFrame) -> Dict:
    """A night's every line (tracking.settle_stars rows): settled n, how often the evaluated side won and the
    ROI per 100 PLN paid after tax had every one been bet (its 'profit std')."""
    done = lines[lines['status'] == 'settled'] if len(lines) else lines
    if done.empty:
        return {'n': 0}
    return {'n': len(done), 'win': 100 * float((done['result'] == 'win').mean()),
            'roi': 100 * float(done['profit std'].mean())}


def last_night_lines(picks: pd.DataFrame, placed: pd.DataFrame, lines: pd.DataFrame, lang: str) -> List[str]:
    """Home's compact last night: our picks, the user's bets (when any) and every line, a sentence each."""
    out = []
    rec = review.record(picks)
    if not rec['bets']:
        out.append(t('v3.last.no_picks', lang))
    elif not rec['settled']:
        out.append(t('v3.last.picks_unsettled', lang, n=rec['bets']))
    else:
        push = t('v3.last.push', lang, n=rec['push']) if rec['push'] else ''
        text = t('v3.last.picks', lang, n=rec['bets'], won=rec['won'], lost=rec['lost'], push=push,
                 units=rec['units'])
        out.append(text + (t('v3.last.pending', lang, n=rec['pending']) if rec['pending'] else ''))
    if placed is not None and len(placed):
        out.append(t('v3.last.placed', lang, n=len(placed), net=float(np.nansum(placed['net PLN']))))
    lr = lines_record(lines)
    if lr['n']:
        out.append(t('v3.last.lines', lang, n=lr['n'], win=lr['win']))
    return out


def outcome_word(result, lang: str) -> str:
    key = result if result in ('win', 'loss', 'push', 'void') else 'pending'
    return t(f'v3.outcome.{key}', lang)


def bet_text(row, lang: str) -> str:
    return f"{side_word(row['pick'], lang)} {row['line']:g} {stat_word(row['bet_type'], lang)}"


def pick_table(settled: pd.DataFrame, lang: str) -> pd.DataFrame:
    """The night's picks: tier, player, bet, odds, our chance, the result, the outcome and net per 100 PLN paid."""
    s = settled
    return pd.DataFrame({
        t('v3.col.tier', lang): [f"{t('v3.tier.' + tier, lang)} #{int(rank)}" if pd.notna(rank) else t('v3.tier.' + tier, lang)
                                   for tier, rank in zip(s['tier'], s['rank'])],
        t('v3.col.player', lang): s['name'].values,
        t('v3.col.bet', lang): [bet_text(r, lang) for _, r in s.iterrows()],
        t('v3.col.odds', lang): s['odds_side'].round(2).values,
        t('v3.col.our_chance', lang): (100 * s['p_win']).round(1).values,
        t('v3.col.actual', lang): s['actual'].values,
        t('v3.col.outcome', lang): [outcome_word(r, lang) for r in s['result']],
        t('v3.col.net100', lang): (100 * s['profit']).round(1).values})


def tier_table(record: pd.DataFrame, lang: str) -> pd.DataFrame:
    """picks_record (or one night's records by tier) as shown."""
    r = record[record['bets'] > 0] if len(record) else record
    rng = [f"{lo:+.0f} … {hi:+.0f}" if pd.notna(lo) else '–'
           for lo, hi in zip(r.get('roi_low', pd.Series(np.nan, index=r.index)),
                             r.get('roi_high', pd.Series(np.nan, index=r.index)))]
    num = lambda c: r[c] if c in r else pd.Series(np.nan, index=r.index)  # noqa: E731
    out = pd.DataFrame({
        t('v3.col.tier', lang): [t('v3.tier.' + x, lang) for x in r['tier']],
        t('v3.col.nights', lang): num('nights').values,
        t('v3.col.picks', lang): r['bets'].values,
        t('v3.col.record', lang): [f"{int(w)}–{int(lo)}–{int(p)}" for w, lo, p in zip(r['won'], r['lost'], r['push'])],
        t('v3.col.pending', lang): r['pending'].values,
        t('v3.col.units', lang): num('units').round(2).values,
        t('v3.col.roi', lang): num('roi_pct').round(1).values,
        t('v3.col.roi_range', lang): rng,
        t('v3.col.our_chance', lang): num('predicted_pct').round(1).values,
        t('v3.col.won_pct', lang): num('win_pct').round(1).values})
    # one night's table has no nights or range: those columns only say something across nights
    return out if 'nights' in r else out.drop(columns=[t('v3.col.nights', lang), t('v3.col.roi_range', lang)])


def night_tiers(settled: pd.DataFrame) -> pd.DataFrame:
    """One night's picks by tier (record() each), the shape tier_table reads."""
    rows = [{'tier': tier, **review.record(settled[settled['tier'] == tier])} for tier in review.PICK_TIERS]
    return pd.DataFrame(rows).fillna({'won': 0, 'lost': 0, 'push': 0, 'pending': 0})


def placed_table(placed: pd.DataFrame, lang: str) -> pd.DataFrame:
    """The user's bets: player, bet, the price taken, the recommended one (when recorded), paid, outcome, net PLN."""
    p = placed
    rec = [f"{l:g} @ {o:.2f}" if pd.notna(l) and pd.notna(o) else '–'
           for l, o in zip(p.get('rec_line', pd.Series(np.nan, index=p.index)),
                           p.get('rec_odds', pd.Series(np.nan, index=p.index)))]
    return pd.DataFrame({
        t('v3.col.player', lang): p['name'].values,
        t('v3.col.bet', lang): [bet_text(r, lang) for _, r in p.iterrows()],
        t('v3.col.taken', lang): [f"{l:g} @ {o:.2f}" for l, o in zip(p['line'], p['odds'])],
        t('v3.col.recommended', lang): rec,
        t('v3.col.paid', lang): p['stake'].values,
        t('v3.col.outcome', lang): [outcome_word(r, lang) for r in p['result']],
        t('v3.col.net_pln', lang): p['net PLN'].round(2).values})


def contributor(row, lang: str) -> str:
    """largest_differences' minutes as words: a possible contributor when they were unusual."""
    if pd.isna(row['minutes']) or pd.isna(row['usual_minutes']):
        return '–'
    if row['minutes_off']:
        return t('v3.review.contrib_minutes', lang, min=row['minutes'], usual=row['usual_minutes'])
    return t('v3.review.contrib_usual', lang, min=row['minutes'])


def largest_table(diffs: pd.DataFrame, lang: str) -> pd.DataFrame:
    return pd.DataFrame({
        t('v3.col.player', lang): diffs['name'].values,
        t('v3.col.stat', lang): [stat_word(s, lang) for s in diffs['bet_type']],
        t('v3.col.projected', lang): diffs['projected'].round(1).values,
        t('v3.col.actual', lang): diffs['actual'].values,
        t('v3.col.difference', lang): diffs['residual'].round(1).values,
        t('v3.col.contributor', lang): [contributor(r, lang) for _, r in diffs.iterrows()]})


def residual_table(by_stat: pd.DataFrame, lang: str) -> pd.DataFrame:
    return pd.DataFrame({
        t('v3.col.stat', lang): [stat_word(s, lang) for s in by_stat['bet_type']],
        t('v3.col.n', lang): by_stat['n'].values,
        t('v3.col.mean_diff', lang): by_stat['mean residual'].round(2).values,
        t('v3.col.mean_miss', lang): by_stat['mean miss'].round(2).values})


def calibration_table(bins: pd.DataFrame, lang: str) -> pd.DataFrame:
    return pd.DataFrame({
        t('v3.col.bin', lang): [f"{b:.0f}–{b + 10:.0f}%" for b in bins['bin']],
        t('v3.col.n', lang): bins['n'].values,
        t('v3.col.our_chance', lang): bins['chance %'].round(1).values,
        t('v3.col.won_pct', lang): bins['won %'].round(1).values,
        t('v3.col.roi_range', lang): [f"{lo:.0f}–{hi:.0f}%" for lo, hi in zip(bins['low %'], bins['high %'])]})


def logloss_verdict(ll: Dict) -> str:
    """'worse' when the whole range is above 0 (the market was closer), 'better' below 0, else 'even'."""
    if ll.get('n', 0) == 0 or pd.isna(ll.get('low')):
        return 'even'
    return 'worse' if ll['low'] > 0 else 'better' if ll['high'] < 0 else 'even'
