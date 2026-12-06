"""The pattern cards of the Props page: one research pattern over time (docs/hipotezy_wyceny.md, "Wzorce w
czasie") on the selected line, as a headline, five answers and its track record (no Streamlit, tested in
test_v2_pattern_card.py).

A card explains a pattern; it never argues for the bet. 'supports' is True or False only when the pattern's test on
new Superbet nights admitted it (mispricing_status.json for H11, H7, H8; reason_lift.json for P2), else None. A
signal whose line or odds are no longer offered says so rather than being shown as live."""
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from components import local_time
from i18n import label, t, value
from metrics import ACTIVE_PROFILE, break_even, no_vig
from reasons import line_record_counts

ADMITTED, REJECTED, NO_SIGNALS = 'admitted', 'rejected', 'no_signals'
NEED_NIGHTS = 10


def _known(v) -> bool:
    return v is not None and not (isinstance(v, float) and np.isnan(v)) and v is not pd.NA


def side_odds(row: Dict, side: str) -> float:
    return float(row['over_odds'] if side == 'Over' else row['under_odds'])


def needed_pp(row: Dict, side: str, profile: str = ACTIVE_PROFILE) -> float:
    """How far above its margin-free price the side's current odds need it to win after tax, pp."""
    p_over = float(no_vig(row['over_odds'], row['under_odds'])[0])
    p_book = p_over if side == 'Over' else 1 - p_over
    return 100 * (float(break_even(side_odds(row, side), profile)) - p_book)


def tested(status: Optional[Dict], d: str, nights: int, lang: str) -> str:
    word = (status or {}).get('status')
    if word in (ADMITTED, REJECTED, NO_SIGNALS):
        return t(f'pattern.tested.{word}', lang)
    return t('pattern.tested.wait', lang, d=d, nights=nights, need=NEED_NIGHTS)


def track(record: Optional[Dict], lang: str) -> str:
    """The recognition's numbers of one hypothesis (time_patterns.json result.recognition[h])."""
    a, b = (record or {}).get('a') or {}, (record or {}).get('b') or {}
    if not b.get('settled') or not _known(b.get('won %')):
        return t('pattern.track.none', lang)
    return t('pattern.track', lang, settled=b['settled'], nights=b.get('nights'), won=b['won %'],
             price=b['price %'], taken=a.get('settled') or 0, roi=a.get('ROI after tax %') or 0.0)


def signal_card(s: Dict, row: Dict, records: Dict, statuses: Dict, lang: str,
                profile: str = ACTIVE_PROFILE) -> Dict:
    """One H11 / H7 / H8 signal (time_patterns.detect row) on the selected line (row: bet_type, line, over_odds,
    under_odds). records: time_patterns.json; statuses: mispricing.hypothesis_status()."""
    h, side, stat = s['hypothesis'], s['side'], s['bet_type']
    values = {k: v for k, v in s.items() if _known(v) and not isinstance(v, (list, dict))}
    values.update(side=value(side, lang), stat=label(stat, lang), line=float(s['line']))
    if h == 'H7':
        values['why'] = t(f"pattern.what.H7.{s['why']}", lang)
    if h == 'H8':
        values.update(prev_at=local_time(s.get('prev_at')) if _known(s.get('prev_at')) else '…',
                      at=local_time(s['at']), over=100 * float(no_vig(s['over_odds'], s['under_odds'])[0]),
                      prev_over=100 * s['prev_over'])
    result = records.get('result') or {}
    rec = (result.get('recognition') or {}).get(h)
    nights = int(((result.get('evaluation') or {}).get(h) or {}).get('a', {}).get('nights') or 0)
    b = (rec or {}).get('b') or {}
    need = needed_pp(row, side, profile)
    now_odds = side_odds(row, side)
    if _known(b.get('won − price pp')):
        gap = t('pattern.gap', lang, edge=b['won − price pp'], settled=b['settled'], low=b['low'], high=b['high'],
                odds=now_odds, needed=need)
    else:
        gap = t('pattern.gap.none', lang, odds=now_odds, needed=need)
    live = abs(float(row['line']) - float(s['line'])) < 1e-9 and now_odds >= float(s['odds']) - 1e-9
    until = (t('pattern.until.open', lang, side=values['side'], stat=values['stat'], line=float(s['line']),
               odds=float(s['odds'])) if live else
             t('pattern.until.gone', lang, side=values['side'], line=float(s['line']), odds=float(s['odds']),
               now_line=float(row['line']), now_odds=now_odds))
    status = (statuses or {}).get(h)
    admitted = (status or {}).get('status') == ADMITTED
    return {'hypothesis': h, 'live': live,
            'supports': (side == row.get('side')) if admitted and live and row.get('side') else None,
            'title': t('pattern.headline', lang, name=t(f'pattern.name.{h}', lang), side=values['side'],
                       stat=values['stat'], line=float(s['line'])),
            'answers': [(t('pattern.q.what', lang), t(f'pattern.what.{h}' + ('.same' if h == 'H8' and
                                                                          values['prev_line'] == values['line']
                                                                          else ''), lang, **values)),
                        (t('pattern.q.why', lang), t(f'pattern.why.{h}', lang)),
                        (t('pattern.q.gap', lang), gap),
                        (t('pattern.q.until', lang), until),
                        (t('pattern.q.tested', lang),
                         tested(status, (records.get('d_of') or {}).get(h, records.get('d', '')), nights, lang))],
            'track': track(rec, lang),
            'mark': s.get('prev_night') if h == 'H11' else None}


def record_card(nights: pd.DataFrame, row: Dict, lift: Dict, d: str, lang: str) -> Optional[Dict]:
    """P2 (his record against his lines) from reasons.line_record_nights (each settled night's line, result and
    diff, oldest first); None with fewer than 3. The text gives the same games against each night's own line (what
    P2 counts) and against tonight's (what the charts draw), so neither reading contradicts the page. lift:
    reasons.lift_status()['line_record']. 'counted': the nights counted, outlined on the chart."""
    counts = line_record_counts(nights, float(row['line']))
    if counts is None:
        return None
    stat = label(row['bet_type'], lang)
    over_sign = (lift or {}).get('over_sign', 1)
    admitted = (lift or {}).get('status') == 'lift' and (lift or {}).get('verified', True)
    supports = None
    if admitted and row.get('side'):
        favours_over = bool(over_sign * counts['mean'] > 0)
        supports = favours_over == (row['side'] == 'Over')
    status = {'status': ADMITTED} if admitted else {'status': (lift or {}).get('status')}
    return {'hypothesis': 'P2', 'live': True, 'supports': supports,
            'title': t('pattern.headline', lang, name=t('pattern.name.P2', lang), side=value(row.get('side', ''), lang),
                       stat=stat, line=float(row['line'])),
            'answers': [(t('pattern.q.what', lang), t('pattern.what.P2', lang, **(counts | {'stat': stat}))),
                        (t('pattern.q.why', lang), t('pattern.why.P2', lang)),
                        (t('pattern.q.gap', lang), t('pattern.gap.P2', lang)),
                        (t('pattern.q.until', lang), t('pattern.until.P2', lang, stat=stat)),
                        (t('pattern.q.tested', lang), tested(status, d, int((lift or {}).get('nights') or 0), lang))],
            'track': t('pattern.track.none', lang), 'mark': None, 'last_lines': counts['k'],
            'counted': counts['dates']}


def cards_for(row: Dict, signals: pd.DataFrame, records: Dict, statuses: Dict, nights: pd.DataFrame, lift: Dict,
              d: str, lang: str, profile: str = ACTIVE_PROFILE) -> List[Dict]:
    """Every card for the selected line (row: event_id, player_id, bet_type, line, odds, side): its H11 / H7 / H8
    signals (patterns_tonight rows) and P2 (nights: reasons.line_record_nights)."""
    cards = []
    if signals is not None and len(signals):
        mine = signals[(signals['event_id'] == row['event_id']) & (signals['player_id_ESPN'] == row['player_id'])
                       & (signals['bet_type'] == row['bet_type'])]
        # each hypothesis and side once: its latest signal
        for s in mine.sort_values('at').drop_duplicates(['hypothesis', 'side'], keep='last').to_dict('records'):
            cards.append(signal_card(s, row, records, statuses, lang, profile))
    p2 = record_card(nights, row, lift, d, lang)
    return cards + ([p2] if p2 else [])
