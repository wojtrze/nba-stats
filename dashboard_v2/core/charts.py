"""Plotly charts shared by the v2 pages, in one consistent style: over the line = green, under = red, the line
dashed, averages orange."""
from typing import Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

OVER, UNDER, PUSH, NEUTRAL, AVERAGE = '#16a34a', '#dc2626', '#9aa5b1', '#3b82f6', '#f59e0b'


def layout(fig: go.Figure, height: int, title: str = '', **kw):
    # the legend sits on the plot's top edge, below the title (which gets its own band of the margin)
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=70 if title else 30, b=10), title=title,
                      legend=dict(orientation='h', y=1.0, yanchor='bottom', x=0), **kw)
    return fig


def show(fig: go.Figure, key: Optional[str] = None):
    st.plotly_chart(fig, width='stretch', key=key, config={'displayModeBar': False})


def game_log(games: pd.DataFrame, stat: str, line: Optional[float] = None, last: Optional[int] = None,
             minutes: bool = False, title: str = '') -> go.Figure:
    """Bars per game (green over / red under the line; blue without a line, faded for preseason), with the
    5- and 10-game rolling averages and optionally minutes on a second axis."""
    g = games.tail(last) if last else games
    x = g['game_label'] + ' ' + g['Date'].dt.strftime('%y')
    if line is not None:
        colours = np.where(g[stat] > line, OVER, np.where(g[stat] < line, UNDER, PUSH))
    else:
        colours = np.where(g['season_type'] == 'pre', '#93c5fd', NEUTRAL)
    fig = go.Figure()
    fig.add_bar(x=x, y=g[stat], marker_color=colours, name=stat,
                customdata=np.stack([g['Result'], g['MIN'].round(0), g['season_type']], axis=1),
                hovertemplate=f"%{{x}}<br>{stat}: %{{y}}<br>%{{customdata[0]}} · %{{customdata[1]}} min · "
                              f"%{{customdata[2]}}<extra></extra>")
    for n, dash in ((5, 'solid'), (10, 'dot')):
        avg = games[stat].rolling(n, min_periods=1).mean().loc[g.index]
        fig.add_scatter(x=x, y=avg, mode='lines', name=f"{n}-game avg", line=dict(color=AVERAGE, dash=dash))
    if minutes:
        fig.add_scatter(x=x, y=g['MIN'], mode='lines+markers', name='minutes', yaxis='y2',
                        line=dict(color='#94a3b8', width=1), marker=dict(size=4))
        fig.update_layout(yaxis2=dict(overlaying='y', side='right', title='min', showgrid=False))
    if line is not None:
        fig.add_hline(y=line, line_dash='dash', line_color='#64748b', annotation_text=f"line {line:g}")
    return layout(fig, 360, title, xaxis=dict(type='category', tickangle=-50), yaxis=dict(title=stat))


def pattern_timeline(games: pd.DataFrame, nightly: pd.Series, stat: str, line: Optional[float] = None,
                     mark=None, labels: Optional[dict] = None, last: int = 10, title: str = '',
                     counted=None) -> go.Figure:
    """A pattern card's timeline (one axis): his last `last` games as bars, each coloured against that night's
    Superbet line (green over, red under, grey push; light grey without a line), the nightly lines as markers,
    tonight's line dashed and the triggering game (`mark`, a date) annotated. nightly: {game date: line}.
    labels: {'line_then', 'no_line', 'tonight', 'trigger'} in the page's language. Each bar with a line carries its
    result − that night's line, so a bar coloured Over below tonight's dashed line explains itself; counted (dates):
    the games a record counts, outlined."""
    labels = {'line_then': "that night's line", 'no_line': 'no Superbet line', 'tonight': 'tonight {line:g}',
              'trigger': 'trigger'} | (labels or {})
    g = games.tail(last)
    days = pd.to_datetime(g['Date']).dt.normalize()
    then = days.map(lambda d: nightly.get(d, np.nan)).astype(float).values
    result = g[stat].astype(float).values
    x = (g['game_label'] if 'game_label' in g else days.dt.strftime('%d.%m')).astype(str).values
    colours = np.where(np.isnan(then), '#cbd5e1',
                       np.where(result > then, OVER, np.where(result < then, UNDER, PUSH)))
    diff = np.where(np.isnan(then), np.nan, result - then)
    hover = [f"{stat}: {r:g}<br>" + (f"{labels['line_then']}: {l:g} ({d:+.1f})" if not np.isnan(l)
                                     else labels['no_line']) for r, l, d in zip(result, then, diff)]
    counted = {pd.Timestamp(d).normalize() for d in (counted or [])}
    outline = np.where(days.isin(counted).values, 3, 0) if counted else 0
    fig = go.Figure()
    fig.add_bar(x=x, y=result, marker_color=colours, name=stat, hovertext=hover,
                marker_line=dict(width=outline, color='#0f172a'),
                text=[f"{d:+.1f}" if not np.isnan(d) else '' for d in diff], textposition='auto',
                insidetextanchor='start', cliponaxis=False, hovertemplate="%{x}<br>%{hovertext}<extra></extra>")
    has = ~np.isnan(then)
    fig.add_scatter(x=x[has], y=then[has], mode='markers', name=labels['line_then'],
                    marker=dict(symbol='line-ew-open', size=28, line=dict(width=4, color='#0f172a')),
                    hovertemplate=f"%{{x}}<br>{labels['line_then']}: %{{y:g}}<extra></extra>")
    if line is not None:
        fig.add_hline(y=line, line_dash='dash', line_color='#64748b',
                      annotation_text=labels['tonight'].format(line=line))
    if mark is not None:
        hit = np.flatnonzero(days.values == pd.Timestamp(mark).normalize().to_datetime64())
        if len(hit):
            i = hit[-1]
            fig.add_annotation(x=x[i], y=result[i], text=f"▼ {labels['trigger']}", showarrow=False, yshift=30,
                               font=dict(color='#334155'))
    # headroom for the labels above the tallest bar (and the trigger mark)
    top = np.nanmax(np.concatenate([result, then, [line if line is not None else 0.0]]))
    return layout(fig, 260, title, xaxis=dict(type='category', tickangle=-50),
                  yaxis=dict(title=stat, range=[0, 1.2 * top if top > 0 else 1]), bargap=0.35)


def distribution(values: pd.Series, stat: str, line: Optional[float] = None, title: str = '') -> go.Figure:
    """How often each result happened, with the line and the average."""
    fig = go.Figure()
    counts = values.round(0).value_counts().sort_index()
    colours = [OVER if line is not None and v > line else UNDER if line is not None and v < line else NEUTRAL
               for v in counts.index]
    fig.add_bar(x=counts.index, y=counts.values, marker_color=colours, name='games',
                hovertemplate=f"{stat} %{{x}}: %{{y}} games<extra></extra>")
    fig.add_vline(x=values.mean(), line_color=AVERAGE, annotation_text=f"avg {values.mean():.1f}",
                  annotation_position='top left')
    if line is not None:
        fig.add_vline(x=line, line_dash='dash', line_color='#64748b', annotation_text=f"line {line:g}")
    return layout(fig, 300, title, xaxis=dict(title=stat), yaxis=dict(title='games'), bargap=0.15)


def change_bars(df: pd.DataFrame, label: str, value: str, highlight: Optional[str] = None, hover: str = '',
                title: str = '') -> go.Figure:
    """Horizontal bars of a change (+ green, − red); rows where `highlight` is true get a dark outline."""
    df = df.iloc[::-1]
    colours = np.where(df[value] > 0, OVER, UNDER)
    outline = np.where(df[highlight], 3, 0) if highlight else 0
    fig = go.Figure(go.Bar(x=df[value], y=df[label], orientation='h', marker_color=colours,
                           marker_line=dict(width=outline, color='#0f172a'), text=df[value].map('{:+.1f}'.format),
                           textposition='outside', hovertext=df[hover] if hover else None,
                           hoverinfo='text' if hover else None))
    fig.add_vline(x=0, line_color='#64748b')
    return layout(fig, 60 + 32 * len(df), title, xaxis=dict(title='change'))


def breakeven_curve(odds: np.ndarray, ev: np.ndarray, now: float, chosen: Optional[float] = None,
                    labels: Optional[dict] = None, title: str = '') -> go.Figure:
    """The expected return per 100 staked after costs (ev net 100) across a range of odds for one side: the zero
    line dashed (break-even), the current odds and the chosen (slider) odds marked. labels: 'x', 'y', 'now',
    'chosen' texts."""
    labels = labels or {}
    fig = go.Figure()
    fig.add_scatter(x=odds, y=ev, mode='lines', line=dict(color=NEUTRAL), name=labels.get('y', 'ev'),
                    hovertemplate="%{x:.2f}: %{y:+.1f}<extra></extra>")
    fig.add_hline(y=0, line_dash='dash', line_color='#64748b')
    fig.add_vline(x=now, line_color=AVERAGE, annotation_text=labels.get('now', 'now'), annotation_position='top left')
    if chosen is not None and abs(chosen - now) > 1e-9:
        fig.add_vline(x=chosen, line_color='#0f172a', line_dash='dot', annotation_text=labels.get('chosen', ''),
                      annotation_position='top right')
    return layout(fig, 260, title, xaxis=dict(title=labels.get('x', 'odds')), yaxis=dict(title=labels.get('y', '')),
                  showlegend=False)


def gap_check(groups, mark: Optional[str] = None, labels: Optional[dict] = None, title: str = '') -> go.Figure:
    """Per gap group (core.analysis.gap_groups): how often the side toward our expectation won next to the price's
    chance, with lines and nights under each group; the group `mark` outlined. labels: 'won', 'price', 'y'."""
    labels = labels or {}
    x = [f"{g}<br>{n} / {k}" for g, n, k in zip(groups['group'], groups['lines'], groups['nights'])]
    outline = [3 if g == mark else 0 for g in groups['group']]
    fig = go.Figure()
    fig.add_bar(x=x, y=groups['won %'], name=labels.get('won', 'won %'), marker_color=NEUTRAL,
                marker_line=dict(width=outline, color='#0f172a'),
                customdata=np.stack([groups['low pp'], groups['high pp']], axis=1),
                hovertemplate="%{y:.1f}% (%{customdata[0]:+.1f} … %{customdata[1]:+.1f} pp)<extra></extra>")
    fig.add_bar(x=x, y=groups['price %'], name=labels.get('price', 'price %'), marker_color=PUSH,
                hovertemplate="%{y:.1f}%<extra></extra>")
    low = float(np.nanmin(groups[['won %', 'price %']].values)) if len(groups) else 40
    return layout(fig, 300, title, barmode='group', yaxis=dict(title=labels.get('y', '%'),
                                                               range=[max(0, low - 10), None]))


def night_map(rows: pd.DataFrame, labels: Optional[dict] = None, title: str = '') -> go.Figure:
    """Tonight's lines (whatif.night_gaps rows with name, bet_type, line, side, side odds, p win %, break-even
    net %): x the gap in the player's spreads, y the distance to break-even after costs in pp, break-even dashed at
    0; Over green, Under red; points above break-even outlined dark (a neutral mark). Each point's customdata[0] is
    its row position in `rows`, for selecting it. labels: 'x', 'y', 'zero', 'Over', 'Under' texts."""
    labels = labels or {}
    fig = go.Figure()
    for side, colour in (('Over', OVER), ('Under', UNDER)):
        part = rows[rows['side'] == side]
        if part.empty:
            continue
        above = part['distance pp'] > 0
        fig.add_scatter(
            x=part['gap sd'], y=part['distance pp'], mode='markers', name=labels.get(side, side),
            marker=dict(color=colour, size=8, opacity=0.75, line=dict(width=np.where(above, 2, 0), color='#0f172a')),
            customdata=np.stack([np.flatnonzero(rows['side'].values == side), part['name'], part['bet_type'],
                                 part['line'], part['side odds'], part['p win %'], part['break-even net %']], axis=1),
            hovertemplate="%{customdata[1]} · %{customdata[2]} " + labels.get(side, side) +
                          " %{customdata[3]} @ %{customdata[4]:.2f}<br>%{customdata[5]:.1f}% / "
                          "%{customdata[6]:.1f}% · %{y:+.1f} pp · %{x:+.2f} sd<extra></extra>")
    fig.add_hline(y=0, line_dash='dash', line_color='#64748b', annotation_text=labels.get('zero', 'break-even'),
                  annotation_position='top left')
    fig.add_vline(x=0, line_color='#cbd5e1')
    return layout(fig, 380, title, xaxis=dict(title=labels.get('x', 'gap in spreads'), zeroline=False),
                  yaxis=dict(title=labels.get('y', 'pp'), zeroline=False))


def star_nights(nights: pd.DataFrame, labels: Optional[dict] = None, title: str = '') -> go.Figure:
    """tracking.star_nights as bars of won % a night (green when above what the price said, red when below), the
    price's % as a line and each night's number of lines above its bar; the overall won % dashed."""
    labels = labels or {}
    fig = go.Figure()
    x = pd.to_datetime(nights['game_date']).dt.strftime('%d.%m')
    colours = np.where(nights['won %'] >= nights['price %'], OVER, UNDER)
    fig.add_bar(x=x, y=nights['won %'], marker_color=colours, name=labels.get('won', 'won %'),
                text=[f"{w}/{n}" for w, n in zip(nights['won'], nights['bets'])], textposition='outside',
                hovertemplate="%{x}: %{y:.0f}% (%{text})<extra></extra>")
    fig.add_scatter(x=x, y=nights['price %'], mode='lines+markers', name=labels.get('price', 'price said %'),
                    line=dict(color=AVERAGE), marker=dict(size=5),
                    hovertemplate="%{x}: %{y:.0f}%<extra></extra>")
    if nights['bets'].sum():
        overall = 100 * nights['won'].sum() / nights['bets'].sum()
        fig.add_hline(y=overall, line_dash='dash', line_color='#64748b',
                      annotation_text=labels.get('overall', 'all nights {v:.0f}%').format(v=overall))
    return layout(fig, 340, title, xaxis=dict(type='category'), yaxis=dict(title='%', range=[0, 115]))
