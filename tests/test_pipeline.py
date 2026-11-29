"""The app's path from a fetch to a settled bet, with the real code at every step and nothing stubbed but the
network: a season of games stored by the scraper's own writer (storage.save_game, players and columns taken from
the recorded ESPN game), a Superbet fetch saved and priced by daily_snapshot.save_superbet (the model, the
calibration refresh, the decisions and the stars), the night's result stored, and the lines settled
(tracking.settle_stars, which the Overview's record and Results → Ratings read). Run with:
python -m pytest tests -m integration"""
import gzip
import json
import os
import sys

import numpy as np
import pandas as pd
import pytest

pytestmark = [pytest.mark.integration, pytest.mark.slow]

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, 'tests', 'fixtures', 'espn_summary_final_2026-11-29.json.gz')
DAYS = [f'2026-11-{d:02d}' for d in range(1, 24, 2)]          # 12 earlier games, every other day
NIGHT, TIP = '2026-11-25', '2026-11-26T00:00:00Z'            # 19:00 ET on Nov 25
FETCHED = '2026-11-25T23:00:00Z'                              # T-60
EVENT = 99


@pytest.fixture
def season(data_dir, monkeypatch):
    """Twelve games of the recorded ESPN game's two teams, each player scoring around his own average."""
    monkeypatch.syspath_prepend(os.path.join(ROOT, 'dashboard'))
    from espn_scraper.boxscore import parse_summary
    from espn_scraper.storage import save_game
    with gzip.open(FIXTURE, 'rt', encoding='utf-8') as f:
        game0, players0 = parse_summary(json.load(f))
    rng = np.random.default_rng(7)
    average = {p['player_id_ESPN']: max(p['PTS'], 2) for p in players0}
    for i, day in enumerate(DAYS + [NIGHT]):
        gid = f'9{i:04d}'
        players = [p | {'game_id': gid, 'Date': day, 'PTS': int(rng.poisson(average[p['player_id_ESPN']]))}
                   for p in players0]
        pts = pd.DataFrame(players).groupby('team')['PTS'].sum()
        game = game0 | {'game_id': gid, 'date': day, 'home_score': int(pts[game0['home']]),
                        'away_score': int(pts[game0['away']])}
        if day != NIGHT:
            save_game(2026, game, players)
    tonight = (game, players)
    return game0, pd.DataFrame(players0).nlargest(4, 'MIN'), tonight


def _offers(game0, top):
    """A Superbet fetch of tonight's game: a PTS line for each of the four busiest players, and the moneyline."""
    props = []
    for p in top.itertuples():
        for side, odds in (('Over', 1.87), ('Under', 1.93)):
            props.append({'name': p.player_display_name, 'name_ESPN': p.player_display_name.replace(' ', ''),
                          'odds': odds, 'line': float(p.PTS) + 0.5, 'over_under': side, 'home': game0['home'],
                          'away': game0['away'], 'bet_type': 'PTS', 'id': f'{p.player_id_ESPN}-{side}',
                          'event_id': EVENT, 'start_time': TIP})
    # as event_game_odds lists them: a moneyline (no line) beside the lines of a total, so `line` is a float column
    markets = [('ML', 'home', None, 1.7), ('ML', 'away', None, 2.15), ('TOTAL', 'over', 221.5, 1.9),
               ('TOTAL', 'under', 221.5, 1.9)]
    game_odds = [{'market': m, 'side': side, 'line': line, 'odds': odds, 'team': game0.get(side),
                  'home': game0['home'], 'away': game0['away'], 'event_id': EVENT, 'start_time': TIP}
                 for m, side, line, odds in markets]
    return {'props': props, 'game_odds': game_odds, 'events': [{'event_id': EVENT, 'start_time': TIP}],
            'fetched': [EVENT]}


def _rotowire(game0, top):
    """RotoWire's page for tonight: the four as starters (the rest of each lineup isn't needed here)."""
    from tests.factories import lineup
    return pd.DataFrame([lineup(name=p.player_display_name, team=p.team, game_date=NIGHT, home=game0['home'],
                                away=game0['away'], side='home' if p.team == game0['home'] else 'away')
                         for p in top.itertuples()]).assign(fetched_at=FETCHED)


@pytest.mark.parametrize('rotowire', ['listed', 'unavailable'])
def test_a_fetch_is_priced_saved_and_settled_with_the_real_code(season, rotowire):
    """'unavailable': RotoWire's fetch failed and nothing was saved before (an empty frame). Until 29.11 that
    failed the pricing and the fetch was saved without picks."""
    import daily_snapshot
    from espn_scraper.storage import load_games, load_player_gamelogs, load_snapshot, save_game
    game0, top, (night_game, night_players) = season
    lineups = _rotowire(game0, top) if rotowire == 'listed' else pd.DataFrame()

    counts = daily_snapshot.save_superbet(_offers(game0, top), lineups, FETCHED, reasons='off')
    assert counts == {'superbet_props': 4, 'superbet_game_odds': 4}
    # only the fetch's own UTC day file was written
    assert os.listdir(os.path.join('data', '2026', 'superbet_props')) == ['2026-11-25.parquet']

    saved = load_snapshot('superbet_props', display_names=False)
    assert saved['player_id_ESPN'].notna().all()                         # every name matched its ESPN player
    assert set(saved['pick']) <= {'Over', 'Under'} and saved['model_pct'].between(1, 99).all()
    assert {'model_version', 'calibration_id', 'stars', 'night_rank', 'decision'} <= set(saved.columns)
    assert saved['prediction_origin'].eq('recorded_live').all()
    odds = load_snapshot('superbet_game_odds', display_names=False)
    assert len(odds) == 4 and odds['model_pct'].notna().all()            # the game model priced every side

    # the night is played and scraped
    save_game(2026, night_game, night_players)
    from loaders import prepare_logs
    from tracking import settle_stars
    logs, games = prepare_logs(load_player_gamelogs([2026])), load_games([2026])
    settled = settle_stars(saved, logs, games)
    assert len(settled) == 4 and settled['status'].eq('settled').all()
    actual = pd.DataFrame(night_players).astype({'player_id_ESPN': int}).set_index('player_id_ESPN')['PTS']
    for r in settled.itertuples():
        scored = actual[r.player_id]
        assert r.actual == scored
        won = scored > r.line if r.pick == 'Over' else scored < r.line
        assert r.result == ('win' if won else 'loss')
        assert r.profit == pytest.approx(r.odds - 1 if won else -1.0)
    assert 'clv %' not in settled or settled['clv %'].isna().all()      # no closing fetch was saved


def test_without_game_logs_the_odds_are_still_saved(data_dir, monkeypatch):
    """A fetch before the first game of a season: the model can't run, the lines are kept without picks."""
    monkeypatch.syspath_prepend(os.path.join(ROOT, 'dashboard'))
    import daily_snapshot
    from espn_scraper.storage import load_snapshot
    game0 = {'home': 'hou', 'away': 'phi'}
    top = pd.DataFrame([{'player_display_name': 'Alperen Sengun', 'PTS': 21, 'player_id_ESPN': 1, 'MIN': 30}])
    counts = daily_snapshot.save_superbet(_offers(game0, top), pd.DataFrame(), FETCHED, reasons='off')
    assert counts['superbet_props'] == 1
    saved = load_snapshot('superbet_props', display_names=False)
    assert 'model_pct' not in saved or saved['model_pct'].isna().all()
