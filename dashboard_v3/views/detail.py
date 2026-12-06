"""Bet detail: one market of tonight, explained before it's researched. The decision (its card), why (the
projection's inputs and every reason in full), where the result may land, what would change it, how the market
moved tonight, then the player's recent games. Save evaluation / Record placed bet keep what was seen and taken."""
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from i18n import t
from nba_core import selection as sel
from nba_core import snapshots
from nba_core.pricing_contract import DECISION_PROFILE, display_pmf

from dashboard_v3.parts import charts, data, detail, ui
from dashboard_v3.parts.bet_card import card as build_card, side_word, stat_word

lang = ui.language()
profile = ui.profile()
now = datetime.now(timezone.utc)

st.title(t('v3.detail.title', lang))
if profile != DECISION_PROFILE:
    st.warning(t('v3.analysis.banner', lang), icon="🧪")

result = data.tonight(profile, now)
records, candidates = result['records'], result['candidates']
live = records[records['rejection'] != sel.GAME_STARTED] if len(records) else records
if live.empty:
    st.info(t('v3.detail.none', lang))
    st.stop()

# the picks first (qualifying, then the watchlist, by rank), then every other line closest to break-even first
order = live.assign(_tier=live['tier'].map({sel.QUALIFIES: 0, sel.WATCHLIST: 1, sel.REJECTED: 2}))
order = order.sort_values(['_tier', 'rank', 'margin_pp'], ascending=[True, True, False], na_position='last')
ids = list(order['market_id'])
by_id = order.set_index('market_id')


def label(m):
    r = by_id.loc[m]
    tag = {sel.QUALIFIES: f"#{r['rank']} ✅", sel.WATCHLIST: f"#{r['rank']} 👀"}.get(r['tier'], '·')
    return f"{tag} {r['name']} · {side_word(r['side'], lang)} {r['line']:g} {stat_word(r['bet_type'], lang)}"


focus = st.session_state.get('v3_focus')
chosen = st.selectbox(t('v3.detail.pick', lang), ids, index=ids.index(focus) if focus in ids else 0,
                      format_func=label)
st.session_state['v3_focus'] = chosen
record = by_id.loc[chosen].copy()
record['market_id'] = chosen
row = candidates.assign(evaluation_id=records['evaluation_id'].values).set_index('evaluation_id') \
    .loc[record['evaluation_id']]
offers, roto = result['offers'], result['rotowire']

# --- 1. the decision ---
past = data.history(record['night'])
change = snapshots.changes(pd.DataFrame([record]), past['evaluations'], past['reviews'], past['bets'])
change = change.iloc[0] if len(change) else None
reasons = data.pick_reasons(record['evaluation_id'], lang, row.to_dict(), roto['lineups'], offers['fetched_at'],
                            roto['fetched_at'])
c = build_card(record, lang, change, reasons, ui.tip(record['start_time'], now))
ui.card(c, 'detail')
picked = c['reasons']['for'] + c['reasons']['against']
if picked:
    with st.expander(t('v3.detail.reasons_all', lang)):
        st.markdown('\n'.join(f"- {r['full']}" for r in picked))

if profile == DECISION_PROFILE:
    left, right = st.columns(2)
    if left.button(t('v3.detail.save', lang), icon="💾", help=t('v3.detail.save_help', lang)):
        snapshots.write_review(pd.DataFrame([record]), now)
        st.toast(t('v3.detail.saved', lang))
    with right.popover(t('v3.detail.record', lang), icon="🧾"):
        with st.form('record_bet'):
            line = st.number_input(t('v3.detail.exec_line', lang), value=float(record['line']), step=0.5)
            odds = st.number_input(t('v3.detail.exec_odds', lang), value=float(record['odds_side']), min_value=1.01,
                                   step=0.01, format="%.2f")
            stake = st.number_input(t('v3.detail.stake', lang), value=10.0, min_value=0.0, step=1.0)
            st.caption(t('v3.detail.record_note', lang))
            if st.form_submit_button(t('v3.detail.submit', lang)):
                from bets import save_bets
                save_bets([detail.bet_record(record, line, odds, stake, now)])
                st.toast(t('v3.detail.recorded', lang))
else:
    st.caption(t('v3.detail.analysis_no_save', lang))

# --- 2. why ---
st.subheader(t('v3.detail.why', lang))
inputs = detail.model_inputs(row, lang)
for start in range(0, len(inputs), 3):
    for col, item in zip(st.columns(3), inputs[start:start + 3]):
        col.metric(item['label'], item['value'])
        if item['note']:
            col.caption(item['note'])

# --- 3. where the result may land ---
st.subheader(t('v3.detail.dist', lang))
games = data.player_games(row['player_id'])
stat = row['bet_type']
values = games[stat] if stat in games else pd.Series(dtype=float)
pmf = display_pmf(values, float(row['line']), row.get('proj avg'), record['side'], record['p_win'], record['p_push'])
if pmf.empty:
    st.caption(t('v3.detail.dist_none', lang))
else:
    labels = {'win': t('v3.detail.dist_win', lang, side=side_word(record['side'], lang)),
              'lose': t('v3.detail.dist_lose', lang), 'push': t('v3.detail.dist_push', lang),
              'line': t('v3.detail.line', lang), 'x': stat_word(stat, lang), 'y': t('v3.detail.dist_y', lang)}
    st.plotly_chart(charts.distribution(pmf, float(row['line']), labels), width='stretch')
    st.caption(t('v3.detail.dist_note', lang))

# --- 4. what would change it ---
st.subheader(t('v3.detail.sens', lang))
from models import load_calibration  # noqa: E402
from whatif import MAX_ODDS, needed_line, needed_odds  # noqa: E402
other = row['under_odds'] if record['side'] == 'Over' else row['over_odds']
coef = load_calibration()
if record['ev_net_100'] > 0:
    st.markdown(t('v3.detail.already', lang))
else:
    need = needed_odds(values, row['line'], row.get('proj avg'), record['side'], record['odds_side'], other, coef,
                       profile)
    st.markdown('- ' + (t('v3.detail.needed_odds', lang, odds=need, now=record['odds_side']) if need
                        else t('v3.detail.needed_odds_none', lang, max=MAX_ODDS)))
    at = needed_line(values, row['line'], row.get('proj avg'), record['side'], record['odds_side'], other, coef,
                     row.get('sd'), profile)
    st.markdown('- ' + (t('v3.detail.needed_line', lang, line=at, now=row['line']) if at is not None
                        else t('v3.detail.needed_line_none', lang)))
scen = data.lineup_scenarios(record['evaluation_id'], row.to_dict(), data.out_tonight(roto['lineups'], row['team']))
# a teammate he has never played without changes nothing: no row for him
scen = scen[scen['games without'] > 0]
if len(scen):
    st.caption(t('v3.detail.scen', lang))
    st.dataframe(pd.DataFrame({
        t('v3.col.teammate', lang): scen['name'], t('v3.col.games_without', lang): scen['games without'],
        t('v3.col.projection_short', lang): scen['proj avg'].round(1),
        t('v3.col.side', lang): [side_word(s, lang) for s in scen['side']],
        t('v3.col.chance', lang): scen['p win %'].round(1), t('v3.col.margin', lang): scen['distance pp'].round(1)}),
        hide_index=True, width='stretch')

# --- 5. how the market moved tonight ---
st.subheader(t('v3.detail.move', lang))
moves = detail.market_moves(past['evaluations'], chosen)
fig = charts.odds_path(moves, {'odds': t('v3.detail.odds', lang)})
if fig is None:
    st.caption(t('v3.detail.move_none', lang))
else:
    st.plotly_chart(fig, width='stretch')

# --- 6. recent games ---
st.subheader(t('v3.detail.hist', lang))
recent = detail.recent_games(games, stat, float(row['line']), record['side'])
if recent.empty:
    st.caption(t('v3.detail.hist_none', lang))
else:
    share = detail.won_share(recent)
    if share is not None:
        st.caption(t('v3.detail.hist_note', lang, n=len(recent), won=100 * share))
    st.plotly_chart(charts.recent(recent, stat, float(row['line']), {
        'win': t('v3.detail.hist_won', lang), 'other': t('v3.detail.hist_other', lang),
        'line': t('v3.detail.line', lang), 'y': stat_word(stat, lang)}), width='stretch')
