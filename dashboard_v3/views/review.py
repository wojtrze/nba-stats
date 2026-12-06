"""Review: how a night went (our picks, your bets, every line, projected vs actual), then Model health (the model on
every settled line: calibration and log loss against the market) and the live picks' record, each kept apart.

The numbers come from nba_core.review; the words and tables from parts.lookback."""
import pandas as pd
import streamlit as st

from i18n import t
from nightly import MODEL_VERSION
from nba_core import review

from dashboard_v3.parts import charts, data, lookback, ui

lang = ui.language()
st.title(t('v3.review.title', lang))
st.caption(t('v3.review.purpose', lang))

nights = data.settled_nights()
if not nights:
    st.info(t('v3.review.no_nights', lang))
    st.stop()
night = st.selectbox(t('v3.review.night', lang), nights, index=0, format_func=lambda n: f"{pd.Timestamp(n):%a %b %d}")

# --- betting outcomes: our picks, your bets ---
st.subheader(t('v3.review.picks', lang))
picks = data.picks_settled(night)
if picks.empty:
    st.caption(t('v3.review.picks_none', lang))
else:
    st.caption(t('v3.review.picks_note', lang))
    st.dataframe(lookback.tier_table(lookback.night_tiers(picks), lang), hide_index=True, width='stretch')
    st.dataframe(lookback.pick_table(picks, lang), hide_index=True, width='stretch')

st.subheader(t('v3.review.placed', lang))
placed = data.placed_settled(night)
if placed.empty:
    st.caption(t('v3.review.placed_none', lang))
else:
    st.caption(t('v3.review.placed_note', lang, net=float(placed['net PLN'].sum()),
                 paid=float(placed['stake'].sum())))
    st.dataframe(lookback.placed_table(placed, lang), hide_index=True, width='stretch')

# --- prediction quality of that night: every line, projected vs actual ---
st.subheader(t('v3.review.lines', lang))
lr = lookback.lines_record(data.night_lines(night))
st.markdown(t('v3.review.lines_text', lang, **lr) if lr['n'] else t('v3.review.lines_none', lang))
with st.expander(t('v3.review.pva', lang), expanded=False):
    points = data.night_points(night)
    if points.empty:
        st.caption(t('v3.review.pva_none', lang))
    else:
        st.caption(t('v3.review.pva_note', lang, n=len(points)))
        st.plotly_chart(charts.projected_vs_actual(points, {'x': t('v3.review.pva_x', lang),
                                                            'y': t('v3.review.pva_y', lang)}), width='stretch')
        st.caption(t('v3.review.resid', lang))
        st.dataframe(lookback.residual_table(review.residuals_by_stat(points), lang), hide_index=True,
                     width='stretch')
        st.caption(t('v3.review.largest', lang))
        from loaders import player_logs
        st.dataframe(lookback.largest_table(review.largest_differences(points, player_logs()), lang),
                     hide_index=True, width='stretch')

# --- model health: the model on every settled line, then the selection's record ---
st.divider()
st.header(t('v3.health.title', lang))
over = review.over_chances(data.season_lines(), MODEL_VERSION)
if over.empty:
    st.info(t('v3.health.none', lang))
else:
    st.caption(t('v3.health.purpose', lang, version=MODEL_VERSION, first=f"{over['game_date'].min():%b %d}",
                 last=f"{over['game_date'].max():%b %d}"))
    st.subheader(t('v3.health.calib', lang))
    bins = review.calibration_bins(over)
    st.plotly_chart(charts.calibration(bins, {'x': t('v3.health.calib_x', lang), 'y': t('v3.health.calib_y', lang),
                                              'dots': t('v3.health.calib_dots', lang)}), width='stretch')
    st.caption(t('v3.health.calib_note', lang))
    st.dataframe(lookback.calibration_table(bins, lang), hide_index=True, width='stretch')

    st.subheader(t('v3.health.logloss', lang))
    ll = review.log_loss_vs_market(over)
    if ll['n']:
        st.markdown(t('v3.health.logloss_text', lang, **{k: ll[k] for k in
                                                          ('model', 'market', 'diff', 'low', 'high', 'n', 'nights')}))
        st.markdown(f"**{t('v3.health.ll_' + lookback.logloss_verdict(ll), lang)}**")
    st.caption(t('v3.health.logloss_note', lang))

st.subheader(t('v3.health.record', lang))
every = data.picks_settled()
record = review.picks_record(every) if len(every) else every
if record.empty or not (record['bets'] > 0).any():
    st.caption(t('v3.health.record_none', lang))
else:
    st.dataframe(lookback.tier_table(record, lang), hide_index=True, width='stretch')
st.caption(t('v3.health.record_note', lang))
