"""dashboard v3's charts (plotly figures, no Streamlit): one accent for what the reader is looking for, neutral gray
for the rest, the line dashed. Colours come from the dataviz reference palette (slot 1 blue, slot 2 orange) and
every coloured thing also has a word: a legend entry or an annotation, never colour alone.

The theme follows Streamlit's (transparent backgrounds); text uses the theme's ink."""
from typing import Optional

import pandas as pd
import plotly.graph_objects as go

ACCENT = '#257de0'      # the winning results / the side's wins
OTHER = '#9c9c9c'       # the losing results
PUSH = '#f47230'        # stake back (a whole-number line)
LINE = '#666666'


def _layout(fig: go.Figure, height: int, title: str = '') -> go.Figure:
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=40 if title else 8, b=8), title=title or None,
                      paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)', bargap=0.15,
                      legend=dict(orientation='h', yanchor='bottom', y=1.0, xanchor='left', x=0),
                      hoverlabel=dict(namelength=0))
    fig.update_xaxes(showgrid=False, zeroline=False)
    fig.update_yaxes(gridcolor='rgba(128,128,128,0.15)', zeroline=False)
    return fig


def distribution(pmf: pd.DataFrame, line: float, labels: dict, title: str = '') -> go.Figure:
    """pricing_contract.display_pmf as bars: the winning results in the accent, the push bar orange, the rest gray;
    the line dashed. labels: {'win', 'push', 'lose', 'line', 'x', 'y'} in the page's language. The bars of each
    region add up to the card's chances exactly."""
    fig = go.Figure()
    shown = visible(pmf, line)
    for region, colour in (('win', ACCENT), ('push', PUSH), ('lose', OTHER)):
        total = pmf.loc[pmf['region'] == region, 'prob'].sum()
        part = shown[shown['region'] == region]
        if part.empty:
            continue
        fig.add_bar(x=part['k'], y=100 * part['prob'], marker_color=colour, marker_line_width=0,
                    name=f"{labels[region]} {100 * total:.0f}%",
                    hovertemplate=f"%{{x}}: %{{y:.1f}}%<extra>{labels[region]}</extra>")
    fig.add_vline(x=line, line_dash='dash', line_color=LINE, line_width=2)
    fig.add_annotation(x=line, y=1, yref='paper', yanchor='bottom', xanchor='left', xshift=4, showarrow=False,
                       text=f"{labels['line']} {line:g}", font=dict(size=12))
    fig.update_xaxes(title_text=labels['x'])
    fig.update_yaxes(title_text=labels['y'], ticksuffix='%')
    fig = _layout(fig, 320, title)
    fig.update_layout(margin=dict(t=56), legend=dict(y=1.12))
    return fig


def visible(pmf: pd.DataFrame, line: float, tail: float = 0.001) -> pd.DataFrame:
    """The results worth drawing: from the first with at least `tail` of the chance below it to the last with
    `tail` above it, always including the line. The totals in the legend still count every result."""
    if pmf.empty:
        return pmf
    cum = pmf['prob'].cumsum()
    low = int(pmf.loc[cum >= tail, 'k'].min())
    high = int(pmf.loc[cum <= 1 - tail, 'k'].max()) + 1 if (cum <= 1 - tail).any() else int(pmf['k'].max())
    low, high = min(low, int(line)), max(high, int(line) + 1)
    return pmf[(pmf['k'] >= low) & (pmf['k'] <= high)]


def recent(games: pd.DataFrame, stat: str, line: float, labels: dict, title: str = '') -> go.Figure:
    """The last games' results of the stat as bars, the side's wins in the accent, the rest gray, tonight's line
    dashed. labels: {'win', 'other', 'line', 'y'}."""
    fig = go.Figure()
    x = pd.to_datetime(games['Date']).dt.strftime('%b %d') + ' ' + games['OPP'].astype(str)
    won = games['result'] == 'win'
    for mask, colour, name in ((won, ACCENT, labels['win']), (~won, OTHER, labels['other'])):
        if mask.any():
            fig.add_bar(x=x[mask], y=games.loc[mask, stat], marker_color=colour, name=name,
                        hovertemplate="%{x}: %{y}<extra></extra>")
    fig.add_hline(y=line, line_dash='dash', line_color=LINE, line_width=2,
                  annotation_text=f"{labels['line']} {line:g}", annotation_position='top left')
    fig.update_xaxes(type='category', categoryorder='array', categoryarray=list(x))
    fig.update_yaxes(title_text=labels['y'])
    return _layout(fig, 280, title)


def odds_path(moves: pd.DataFrame, labels: dict, title: str = '') -> Optional[go.Figure]:
    """The side's odds at each evaluation tonight, as a step line with each point's line in the hover; None with
    fewer than two evaluations (nothing moved)."""
    if len(moves) < 2:
        return None
    when = pd.to_datetime(moves['fetched_at'], utc=True).dt.tz_convert('Europe/Warsaw')
    fig = go.Figure(go.Scatter(x=when, y=moves['odds_side'], mode='lines+markers', line_shape='hv',
                               line=dict(color=ACCENT, width=2), marker=dict(size=8),
                               customdata=moves[['line', 'side']].values,
                               hovertemplate="%{x|%a %H:%M}: %{y:.2f} (%{customdata[1]} %{customdata[0]})"
                                             "<extra></extra>", name=labels['odds']))
    fig.update_yaxes(title_text=labels['odds'])
    return _layout(fig, 240, title)


def _diagonal(fig: go.Figure, low: float, high: float):
    fig.add_scatter(x=[low, high], y=[low, high], mode='lines', line=dict(color=LINE, dash='dash', width=1.5),
                    hoverinfo='skip', showlegend=False)


def projected_vs_actual(points: pd.DataFrame, labels: dict) -> go.Figure:
    """One dot per player-stat: our projection (x) against the result (y), the diagonal dashed. labels: {'x', 'y'}.
    The hover names the player and the stat."""
    fig = go.Figure()
    high = float(max(points['projected'].max(), points['actual'].max(), 1)) * 1.05
    _diagonal(fig, 0, high)
    fig.add_scatter(x=points['projected'], y=points['actual'], mode='markers', showlegend=False,
                    marker=dict(color=ACCENT, size=8, opacity=0.6, line=dict(width=1, color='rgba(255,255,255,0.8)')),
                    customdata=points[['name', 'bet_type']].values,
                    hovertemplate="%{customdata[0]} · %{customdata[1]}<br>%{x:.1f} → %{y:g}<extra></extra>")
    fig.update_xaxes(title_text=labels['x'], range=[0, high])
    fig.update_yaxes(title_text=labels['y'], range=[0, high])
    return _layout(fig, 360)


def calibration(bins: pd.DataFrame, labels: dict) -> go.Figure:
    """calibration_bins: each bin's average chance (x) against how often the Over won (y), with its Wilson 95%
    range as an error bar and n written next to it; the diagonal dashed. labels: {'x', 'y', 'dots'}."""
    fig = go.Figure()
    _diagonal(fig, 0, 100)
    fig.add_scatter(x=bins['chance %'], y=bins['won %'], mode='markers+text', name=labels['dots'],
                    marker=dict(color=ACCENT, size=9), text=[f"n={n:,}" for n in bins['n']],
                    textposition='middle right', textfont=dict(size=11),
                    error_y=dict(type='data', symmetric=False, array=bins['high %'] - bins['won %'],
                                 arrayminus=bins['won %'] - bins['low %'], color=ACCENT, thickness=1.5, width=4),
                    hovertemplate="%{x:.1f}% → %{y:.1f}% (%{text})<extra></extra>")
    fig.update_xaxes(title_text=labels['x'], range=[0, 100], ticksuffix='%')
    fig.update_yaxes(title_text=labels['y'], range=[0, 100], ticksuffix='%')
    return _layout(fig, 380)
