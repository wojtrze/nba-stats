"""All-Star games stay out of every analysis: exhibitions between non-NBA teams distort a player's numbers and
restart his stint (time_patterns.stint_sd). Analyses read logs through storage.load_nba_gamelogs or
models.prepare_logs (NBA teams only); only the storage layer and the data-health audit read the raw files.
Run with: python -m pytest tests"""
import pathlib
import re

import pandas as pd

import espn_scraper.storage as storage

ROOT = pathlib.Path(__file__).resolve().parents[1]
# the stored files themselves: the storage layer, and the audit that checks them as they are
RAW_ALLOWED = {'espn_scraper/storage.py', 'audit/data_health.py'}


def test_load_nba_gamelogs_leaves_the_all_star_games_out(monkeypatch):
    raw = pd.DataFrame({'player_id_ESPN': [1, 1, 1], 'season_type': ['regular', storage.ALL_STAR, 'post'],
                        'team': ['phi', 'world', 'phi'], 'PTS': [20, 31, 25]})
    monkeypatch.setattr(storage, 'load_player_gamelogs', lambda seasons: raw)
    out = storage.load_nba_gamelogs([2026])
    assert out['season_type'].tolist() == ['regular', 'post'] and out.index.tolist() == [0, 1]


def test_no_analysis_reads_the_raw_game_logs():
    """Every call of load_player_gamelogs outside the storage layer is wrapped in prepare_logs, which keeps NBA
    teams only; anything else reads load_nba_gamelogs."""
    offenders = []
    for path in ROOT.rglob('*.py'):
        rel = path.relative_to(ROOT).as_posix()
        if rel in RAW_ALLOWED or '/test_' in f'/{rel}' or rel.startswith(('.', 'tests/')):
            continue
        for n, line in enumerate(path.read_text(encoding='utf-8', errors='ignore').splitlines(), 1):
            if re.search(r'load_player_gamelogs\(', line) and 'prepare_logs(load_player_gamelogs(' not in line \
                    and not line.lstrip().startswith(('def ', '#')):
                offenders.append(f'{rel}:{n}')
    assert not offenders, offenders
