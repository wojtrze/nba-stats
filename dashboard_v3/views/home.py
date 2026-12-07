"""Tonight: what qualifies, the watchlist, what moved, what was set aside and why, and the game markets.

Everything comes from one nba_core.tonight evaluation (selection.select): the page only lays it out."""
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from i18n import t
from nba_core import selection as sel
from nba_core import snapshots
from nba_core.pricing_contract import DECISION_PROFILE

from dashboard_v3.parts import data, ui
from dashboard_v3.parts.bet_card import card as build_card, moves_text, rejection_text, stat_word

lang = ui.language()
profile = ui.profile()
now = datetime.now(timezone.utc)

st.title(t('v3.home.title', lang))
if profile != DECISION_PROFILE:
    st.warning(t('v3.analysis.banner', lang), icon="🧪")

result = data.tonight(profile, now)
candidates, records, state = result['candidates'], result['records'], result['state']
from models import FITTED  # noqa: E402
from nightly import MODEL_VERSION  # noqa: E402
status = data.system_status(now)     # the real fetch time and calibration, even on a night with no lines
# the lines' own calibration when there are lines; else the model's, as Data & system shows it
calibrated = result['priced']['calibration'].iloc[0] == FITTED if len(result['priced']) else status['calibrated']
st.caption(ui.slate_line(records[records['rejection'] != sel.GAME_STARTED] if len(records) else records, lang))
ui.sources_strip(result['sources'], state, {'model_version': MODEL_VERSION}, calibrated, lang)
ui.system_line(status['sources'], status['calibrated'], status['schedule'], lang)

# the picks of both tiers, with what moved since the first look, the last review and the bet
picked = records[records['tier'].isin([sel.QUALIFIES, sel.WATCHLIST])] if len(records) else records
night = records['night'].dropna().min() if len(records) else None
moved = pd.DataFrame(columns=['market_id'])
if len(picked) and night:
    past = data.history(night)
    moved = snapshots.changes(picked, past['evaluations'], past['reviews'], past['bets'])
moved = moved.set_index('market_id') if len(moved) else moved

priced_by_id = candidates.assign(evaluation_id=records['evaluation_id'].values) if len(records) else candidates
rows = priced_by_id.set_index('evaluation_id') if len(priced_by_id) else priced_by_id
offers, roto = result['offers'], result['rotowire']


def card_of(record):
    row = rows.loc[record['evaluation_id']]
    reasons = data.pick_reasons(record['evaluation_id'], lang, row.to_dict(), roto['lineups'],
                                offers['fetched_at'], roto['fetched_at'])
    change = moved.loc[record['market_id']] if record['market_id'] in moved.index else None
    c = build_card(record, lang, change, reasons, ui.tip(record['start_time'], now))
    return record['evaluation_id'], c | {'market_id': record['market_id']}


# --- the decision: what qualifies ---
good = picked[picked['tier'] == sel.QUALIFIES].sort_values('rank') if len(picked) else picked
st.subheader(t('v3.qualifies.title', lang, n=len(good)))
if len(good):
    ui.cards([card_of(r) for _, r in good.iterrows()])
    ui.waiting_note(state, records, lang)
else:
    ui.state_panel(state, records, lang, result['sources'])

# --- the watchlist: one line per team, not qualifying ---
watch = picked[picked['tier'] == sel.WATCHLIST].sort_values('rank') if len(picked) else picked
if len(watch):
    with st.expander(t('v3.watch.title', lang, n=len(watch)), expanded=len(good) > 0):
        st.caption(t('v3.watch.note', lang))
        ui.cards([card_of(r) for _, r in watch.iterrows()])

# --- since you last looked ---
if len(moved):
    reviewed = moved['reviewed_at'].notna().any()
    # each market against the user's review of it, or its first look tonight when it hasn't been reviewed
    since = lambda c: c[snapshots.REVIEW] if c[snapshots.REVIEW] is not None else c[snapshots.FIRST]  # noqa: E731
    changed = [(m, since(c)) for m, c in moved.iterrows() if since(c)]
    title = 'v3.changes.title' if reviewed else 'v3.changes.title_first'
    with st.expander(t(title, lang, n=len(changed)), expanded=False):
        if not changed:
            st.caption(t('v3.changes.none', lang))
        names = picked.set_index('market_id')
        for m, c in changed:
            r = names.loc[m]
            st.markdown(t('v3.changes.row', lang, name=r['name'], stat=stat_word(r['bet_type'], lang),
                          moves=moves_text(c, lang)))
    if profile == DECISION_PROFILE and st.button(t('v3.review.button', lang), help=t('v3.review.help', lang),
                                                 icon="✅"):
        n = snapshots.write_review(picked, now)
        st.toast(t('v3.review.done', lang, n=n))
        st.rerun()

# --- what was set aside, and why ---
aside = records[records['tier'] == sel.REJECTED] if len(records) else records
if len(aside):
    counts = sel.rejection_counts(candidates)
    with st.expander(t('v3.rejected.title', lang, n=len(aside)), expanded=False):
        st.caption(t('v3.rejected.counts', lang, counts=', '.join(
            f"{t('v3.reject.' + r, lang)} {n}" for r, n in counts.items() if n)))
        shown = aside[aside['rejection'] != sel.GAME_STARTED]
        table = pd.DataFrame({t('v3.col.player', lang): shown['name'],
                              t('v3.col.stat', lang): [stat_word(s, lang) for s in shown['bet_type']],
                              t('v3.col.reason', lang): [rejection_text(r, lang) for _, r in shown.iterrows()],
                              t('v3.col.margin', lang): shown['margin_pp'].round(1)})
        st.dataframe(table, hide_index=True, width='stretch', height=320)

# --- game markets: priced for reference, never qualifying ---
games = data.game_markets(offers['game_odds'], roto['lineups'])
with st.expander(t('v3.games.title', lang), expanded=False):
    st.caption(t('v3.games.note', lang))
    if not games:
        st.caption(t('v3.games.none', lang))
    else:
        rows_ = []
        for g in games:
            p = g['projection']
            rows_.append({t('v3.col.game', lang): f"{g['away'].upper()} @ {g['home'].upper()}",
                          t('v3.col.tip', lang): ui.tip(g['start_time'], now),
                          t('v3.col.projection', lang): f"{g['away'].upper()} {p['away_pts']:.0f} – "
                                                        f"{g['home'].upper()} {p['home_pts']:.0f}",
                          t('v3.col.offer', lang): ' | '.join(ui.describe_outcome(e, lang)
                                                              for _, e in g['edges'].iterrows())})
        st.dataframe(pd.DataFrame(rows_), hide_index=True, width='stretch')

# --- last night, compact (the Review page has the rest) ---
done = data.settled_nights()
if done:
    from dashboard_v3.parts import lookback
    last = done[0]
    with st.container(border=True):
        st.markdown(f"**{t('v3.last.title', lang, night=f'{pd.Timestamp(last):%a %b %d}')}**")
        st.markdown('\n'.join('- ' + line for line in lookback.last_night_lines(
            data.picks_settled(last), data.placed_settled(last), data.night_lines(last), lang)))
        if 'review' in ui.PAGES:
            st.page_link(ui.PAGES['review'], label=t('v3.last.open', lang), icon="📊")
