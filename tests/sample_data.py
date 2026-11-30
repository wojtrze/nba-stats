"""A small but complete data/ folder for rendering the dashboard's pages in tests, written by the app's own code: a
season of games stored by storage.save_game (players and columns of the recorded ESPN game), last night's
Superbet fetch priced by daily_snapshot.save_superbet and settled (its game stored), tonight's fetch priced, a
RotoWire version for each, quotes, and the fetch worker switched off (the Data center must never start fetching).

    from tests.sample_data import build
    build(folder)        # folder/data/... ; the pages read it with the working directory set to folder

Dates are relative to today, so 'tonight' is always tonight.
"""
import gzip
import json
import os
from datetime import date, datetime, timedelta, timezone

import numpy as np
import pandas as pd

from tests.factories import lineup

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE = os.path.join(ROOT, 'tests', 'fixtures', 'espn_summary_final_2026-11-29.json.gz')


def _stamp(t: datetime) -> str:
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


def _offers(game0, top, event, tip):
    props = []
    for p in top.itertuples():
        for side, odds in (('Over', 1.87), ('Under', 1.93)):
            props.append({'name': p.player_display_name, 'name_ESPN': p.player_display_name.replace(' ', ''),
                          'odds': odds, 'line': float(p.PTS) + 0.5, 'over_under': side, 'home': game0['home'],
                          'away': game0['away'], 'bet_type': 'PTS', 'id': f'{event}-{p.player_id_ESPN}-{side}',
                          'event_id': event, 'start_time': _stamp(tip)})
    markets = [('ML', 'home', None, 1.7), ('ML', 'away', None, 2.15), ('TOTAL', 'over', 221.5, 1.9),
               ('TOTAL', 'under', 221.5, 1.9), ('SPREAD', 'home', -4.5, 1.9), ('SPREAD', 'away', 4.5, 1.9)]
    odds = [{'market': m, 'side': s, 'line': line, 'odds': o, 'team': game0.get(s), 'home': game0['home'],
             'away': game0['away'], 'event_id': event, 'start_time': _stamp(tip)} for m, s, line, o in markets]
    return {'props': props, 'game_odds': odds, 'events': [{'event_id': event, 'start_time': _stamp(tip)}],
            'fetched': [event]}


def _lineups(game0, top, night: date, fetched: datetime) -> pd.DataFrame:
    rows = [lineup(name=p.player_display_name, team=p.team, game_date=night.isoformat(), home=game0['home'],
                   away=game0['away'], side='home' if p.team == game0['home'] else 'away') for p in top.itertuples()]
    rows[-1] |= {'role': 'may_not_play', 'play_pct': 50, 'injury': 'Ques'}           # one questionable player
    return pd.DataFrame(rows).assign(fetched_at=_stamp(fetched))


def build(folder: str, today: date = None) -> str:
    """Write the sample data/ under `folder`; returns folder."""
    import daily_snapshot
    import fetch_loop
    from espn_scraper.boxscore import parse_summary
    from espn_scraper.storage import append_snapshot, save_game, set_checked_through
    today = today or datetime.now(timezone.utc).date()
    here = os.getcwd()
    os.makedirs(os.path.join(folder, 'data', '2026'), exist_ok=True)
    os.chdir(folder)
    try:
        with open(fetch_loop.SETTINGS_FILE, 'w', encoding='utf-8') as f:
            json.dump({'enabled': False, 'keep_awake': False}, f)              # the pages must not fetch
        with gzip.open(FIXTURE, 'rt', encoding='utf-8') as f:
            game0, players0 = parse_summary(json.load(f))
        top = pd.DataFrame(players0).nlargest(4, 'MIN')
        rng = np.random.default_rng(7)
        average = {p['player_id_ESPN']: max(p['PTS'], 2) for p in players0}
        nights = [today - timedelta(days=d) for d in range(25, 1, -2)] + [today - timedelta(days=1)]

        def played(i, night):
            gid = f'9{i:04d}'
            players = [p | {'game_id': gid, 'Date': night.isoformat(),
                            'PTS': int(rng.poisson(average[p['player_id_ESPN']]))} for p in players0]
            pts = pd.DataFrame(players).groupby('team')['PTS'].sum()
            return game0 | {'game_id': gid, 'date': night.isoformat(), 'home_score': int(pts[game0['home']]),
                            'away_score': int(pts[game0['away']])}, players

        for i, night in enumerate(nights[:-1]):
            save_game(2026, *played(i, night))
        # last night: fetched at T-60, priced, then played and stored
        last = nights[-1]
        tip = datetime(last.year, last.month, last.day, 23, 30, tzinfo=timezone.utc)
        fetched = tip - timedelta(hours=1)
        rw = _lineups(game0, top, last, fetched)
        append_snapshot('rotowire_lineups', rw)
        offers = _offers(game0, top, 101, tip)
        daily_snapshot.save_superbet(offers, rw, _stamp(fetched), reasons='off')
        fetch_loop.save_quotes(offers, _stamp(fetched), 'T-60')
        fetch_loop.save_quotes(offers, _stamp(tip - timedelta(minutes=5)), 'T-5')   # the close
        save_game(2026, *played(len(nights), last))
        set_checked_through(2026, last.isoformat())
        # tonight: fetched now, the game later
        tip = datetime(today.year, today.month, today.day, 23, 30, tzinfo=timezone.utc)
        if tip <= datetime.now(timezone.utc):
            tip += timedelta(days=1)
        fetched = datetime.now(timezone.utc).replace(microsecond=0)
        rw = _lineups(game0, top, tip.date(), fetched)
        append_snapshot('rotowire_lineups', rw)
        offers = _offers(game0, top, 102, tip)
        daily_snapshot.save_superbet(offers, rw, _stamp(fetched), reasons='off')
        fetch_loop.save_quotes(offers, _stamp(fetched), 'hourly')
        daily_snapshot.log_run(fetched, 'snapshot', 'scheduled hourly', 0, 30.0, 'sample fetch')
    finally:
        os.chdir(here)
    return folder
