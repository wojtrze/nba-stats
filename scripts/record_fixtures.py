"""Record real responses for the contract tests (tests/test_contracts.py) into tests/fixtures/. Run by hand when a
site changed its format (a contract test or a live fetch broke), never by pytest:

    python scripts/record_fixtures.py               # all of them: 5 requests (2 ESPN, 1 Superbet, 1 RotoWire, …)
    python scripts/record_fixtures.py rotowire      # one source: espn, superbet or rotowire

Each goes through the app's own client (ESPN's polite delay, Superbet's PoliteClient with its block, budget and
the scheduled fetches' cooldown, RotoWire's fetch_html), so it can't collide with the dashboard's schedule.
The recordings are public sports data only; ESPN summaries keep the parts parse_summary reads (header, boxscore).
After recording, the script prints what the app's parsers read from each; then run python -m pytest -m contract.
Older recordings can be deleted once the new ones pass (tests/test_feeds.py keeps its own 20.10 pages).
"""
import gzip
import json
import os
import sys
from datetime import date, datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
FIXTURES = os.path.join(ROOT, 'tests', 'fixtures')
DAY = date.today().isoformat()                 # each recording is named by its day; the tests read the newest


def _write_json(name: str, data):
    path = os.path.join(FIXTURES, name)
    with gzip.open(path, 'wt', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=0)
    print(f"  {name}: {os.path.getsize(path) / 1024:.0f} KB")


def espn():
    import pandas as pd
    from espn_scraper import client
    from espn_scraper.boxscore import is_final, parse_summary
    games = pd.read_csv(os.path.join('data', '2026', 'games.csv'))
    final_id = str(games.sort_values('date')['game_id'].iloc[-1])            # the newest stored game
    today = client.scoreboard(date.today().strftime('%Y%m%d'))
    upcoming = [e['id'] for e in today.get('events', [])
                if not e['competitions'][0]['status']['type'].get('completed')]
    for kind, game_id in (('final', final_id), ('not_final', upcoming[0] if upcoming else None)):
        if game_id is None:
            print(f"  espn {kind}: no such game today, kept the old recording")
            continue
        summary = client.summary(game_id)
        trimmed = {k: summary[k] for k in ('header', 'boxscore') if k in summary}
        _write_json(f'espn_summary_{kind}_{DAY}.json.gz', trimmed)
        if is_final(trimmed):
            game, players = parse_summary(trimmed)
            print(f"    {game['away']} @ {game['home']} {game['away_score']}-{game['home_score']}, "
                  f"{len(players)} players")


def superbet():
    import pandas as pd
    import fetch_loop
    import superbet_fetcher
    from daily_snapshot import claim_superbet
    from espn_scraper.storage import latest_snapshot
    wait = claim_superbet(fetch_loop.SCHEDULED_GAP)
    if wait:
        print(f"  superbet: contacted recently, try again in {wait.total_seconds() / 60:.0f} min")
        return
    saved = latest_snapshot('superbet_props', columns=['event_id', 'start_time'], display_names=False)
    ahead = saved[pd.to_datetime(saved['start_time'], utc=True) > datetime.now(timezone.utc)]
    if ahead.empty:
        print("  superbet: no game ahead in the latest snapshot, kept the old recording")
        return
    event = superbet_fetcher.fetch_event(int(ahead['event_id'].iloc[0]), superbet_fetcher.client())
    _write_json(f'superbet_event_{DAY}.json.gz', event)
    props, odds = superbet_fetcher.event_props(event), superbet_fetcher.event_game_odds(event)
    print(f"    {event['matchName']}: {len(props)} prop outcomes, {len(odds)} game odds")


def rotowire():
    import lineup_fetcher
    html = lineup_fetcher.fetch_html()
    path = os.path.join(FIXTURES, f'rotowire_lineups_{DAY}.html.gz')
    with gzip.open(path, 'wt', encoding='utf-8') as f:
        f.write(html)
    print(f"  {os.path.basename(path)}: {os.path.getsize(path) / 1024:.0f} KB")
    rows = lineup_fetcher.parse_lineups(html)
    print(f"    {len(rows)} players, {len({r['team'] for r in rows})} teams")


SOURCES = {'espn': espn, 'superbet': superbet, 'rotowire': rotowire}

if __name__ == '__main__':
    os.makedirs(FIXTURES, exist_ok=True)
    for name in sys.argv[1:] or list(SOURCES):
        print(name)
        SOURCES[name]()
