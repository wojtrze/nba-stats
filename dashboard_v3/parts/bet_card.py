"""One pick as a card, in plain words (no Streamlit, tested in test_bet_card.py).

A card is built from one evaluation (nba_core.snapshots.evaluation_records row), what moved since the user's last
look (snapshots.changes row) and the reasons for and against (reasons.prop_reasons). It never says "bet": a
watchlist card says how far short of break-even it is.

Reasons on a card are only what the model uses (its drivers) or what a test admitted (a context feature with
lift, an admitted hypothesis), plus the cautions (warnings). Hypotheses under test, the economics line (the card's
own numbers say it) and flags (a flagged line never reaches a card) stay off.
"""
from typing import Dict, List, Optional

import pandas as pd

from i18n import t
from nba_core.pricing_contract import chance_words
import json

from nba_core.selection import DUPLICATE, QUALIFIES, REJECTED, STALE_ODDS, TEAM_SELECTION

MAX_REASONS = 3
VALIDATED = {'admitted', 'lift'}


def _known(v) -> bool:
    return v is not None and not (isinstance(v, float) and pd.isna(v)) and v is not pd.NA


def stat_word(stat: str, lang: str) -> str:
    try:
        return t(f'v3.stat.{stat}', lang)
    except KeyError:
        return stat


def side_word(side: str, lang: str) -> str:
    try:
        return t(f'v3.side.{side}', lang)
    except KeyError:
        return side


def lineup_word(role, lang: str) -> str:
    """RotoWire's role (models.rotowire_status) as a status word: confirmed / expected starter, bench, not listed;
    a may-not-play role ('Ques 50%') as RotoWire writes it."""
    role = '' if not _known(role) else str(role)
    if role == 'starter ✔':
        return t('v3.lineup.confirmed', lang)
    if role == 'starter':
        return t('v3.lineup.expected', lang)
    if role == 'bench':
        return t('v3.lineup.bench', lang)
    return role or t('v3.lineup.unknown', lang)


def short(text: str) -> str:
    """A reason's first sentence: what a card has room for (the whole text is on the Bet detail page)."""
    text = (text or '').strip()
    cut = text.find('. ')
    return text if cut < 0 else text[:cut + 1]


def card_reasons(reasons: List[Dict]) -> Dict[str, List[Dict]]:
    """{'for': [...], 'against': [...]}, at most MAX_REASONS each, biggest model impact first. Each item: {'text' (its
    first sentence), 'full', 'tag': 'model' (a model driver) / 'observed' (a tested context fact) / 'caution' (a
    warning), 'impact_pp' (how much a model driver moves our chance, else None)}."""
    from reasons import CONTEXT, DRIVER, MISPRICING, WARNING
    picked = {'for': [], 'against': []}
    for r in reasons:
        if r.get('flag'):
            continue
        kind = r.get('kind')
        if kind == DRIVER and r.get('used_by_model') and r.get('supports') is not None:
            tag = 'model'
        elif kind in (CONTEXT, MISPRICING) and r.get('validation') in VALIDATED and r.get('verified') is not False \
                and r.get('supports') is not None:
            tag = 'observed'
        elif kind == WARNING:
            picked['against'].append({'text': short(r['text']), 'full': r['text'], 'tag': 'caution',
                                      'size': float('inf'), 'impact_pp': None})
            continue
        else:
            continue
        side = 'for' if r['supports'] else 'against'
        size = abs(r['impact_pp']) if _known(r.get('impact_pp')) else 0.0
        picked[side].append({'text': short(r['text']), 'full': r['text'], 'tag': tag, 'size': size,
                             'impact_pp': r.get('impact_pp') if tag == 'model' else None})
    for side in picked:
        picked[side] = [{k: v for k, v in r.items() if k != 'size'}
                        for r in sorted(picked[side], key=lambda r: -r['size'])[:MAX_REASONS]]
    return picked


def rejection_text(record, lang: str) -> str:
    """Why a line was set aside, in plain words (selection's rejection and its values)."""
    raw = record.get('rejection_values')
    values = json.loads(raw) if isinstance(raw, str) and raw else (raw if isinstance(raw, dict) else {})
    code = record.get('rejection')
    detail = values.get('why') or (code if code in (STALE_ODDS, DUPLICATE, TEAM_SELECTION) else None)
    if detail:
        try:
            return t(f'v3.why.{detail}', lang, **values)
        except KeyError:
            pass
    return t(f'v3.reject.{code}', lang) if code else ''


def _fmt(field: str, v) -> str:
    if v is None:
        return '–'
    if field == 'odds':
        return f"{float(v):.2f}"
    if field == 'line':
        return f"{float(v):g}"
    return str(v)


def moves_text(moves: Optional[Dict], lang: str) -> str:
    """'line 22.5 → 21.5, odds 1.91 → 1.83' from snapshots.changes' {field: (was, is)}; '' when nothing moved."""
    if not moves:
        return ''
    out = []
    for field in ('line', 'side', 'odds', 'lineup'):
        if field in moves:
            was, now = moves[field]
            if field == 'side':
                was, now = side_word(was or '', lang), side_word(now or '', lang)
            elif field == 'lineup':
                was, now = lineup_word(was, lang), lineup_word(now, lang)
            out.append(t(f'v3.move.{field}', lang, was=_fmt(field, was), now=_fmt(field, now)))
    return ', '.join(out)


def card(record, lang: str, change=None, reasons: Optional[List[Dict]] = None, tip: str = '') -> Dict:
    """Everything one card shows: head, game, bet, figures [{label, value, help}], note, push, reasons {for,
    against}, status, moved. record: an evaluation_records row; change: its snapshots.changes row (None = not
    known); tip: its tip-off as the page prints it."""
    r = record
    if r['tier'] == REJECTED:
        head = t('v3.card.rejected', lang, why=rejection_text(r, lang))
    elif r['tier'] == QUALIFIES:
        head = t('v3.card.rank_q', lang, rank=int(r['rank']))
    elif r['margin_pp'] >= 0:
        head = t('v3.card.rank_above', lang, rank=int(r['rank']), above=r['margin_pp'])
    else:
        head = t('v3.card.rank_short', lang, rank=int(r['rank']), short=-r['margin_pp'])
    game = f"{str(r['away']).upper()} @ {str(r['home']).upper()}" + (f" · {tip}" if tip else '')
    bet = t('v3.card.bet', lang, name=r['name'], side=side_word(r['side'], lang), line=f"{float(r['line']):g}",
            stat=stat_word(r['bet_type'], lang), odds=float(r['odds_side']))
    figures = [
        {'label': t('v3.card.chance', lang), 'value': f"{100 * r['p_win']:.0f}%",
         'note': t('v3.card.chance_words', lang, n=chance_words(r['p_win']))},
        {'label': t('v3.card.break_even', lang), 'value': f"{r['break_even_pct']:.1f}%",
         'help': t('v3.card.be_help', lang)},
        {'label': t('v3.card.margin', lang), 'value': f"{r['margin_pp']:+.1f} pp"},
        {'label': t('v3.card.ev', lang), 'value': f"{r['ev_net_100']:+.1f}", 'note': t('v3.card.ev_unit', lang),
         'help': t('v3.card.ev_help', lang)}]
    note = t('v3.card.untested', lang) if r['ev_positive'] and r['tier'] != QUALIFIES else ''
    push = t('v3.card.push', lang, p=100 * r['p_push']) if _known(r['p_push']) and r['p_push'] > 0 else ''
    fresh = change['freshness'] if change is not None and _known(change.get('freshness')) else 'current'
    data = 'limited' if r.get('rejection') == 'data_quality' else 'ok'
    status = t('v3.card.status', lang, fresh=t(f'v3.fresh.{fresh}', lang), lineup=lineup_word(r['lineup_role'], lang),
               data=t(f'v3.data.{data}', lang))
    moved = ''
    if change is not None:
        since_review = change.get('since_review')
        if since_review is not None:
            text = moves_text(since_review, lang)
            moved = t('v3.card.moved', lang, moves=text) if text else ''
        else:
            text = moves_text(change.get('since_first'), lang)
            moved = t('v3.card.moved_first', lang, moves=text) if text else ''
    return {'head': head, 'game': game, 'bet': bet, 'figures': figures, 'note': note, 'push': push,
            'reasons': card_reasons(reasons or []), 'status': status, 'moved': moved}
