"""The default test run with branch coverage, reported per risk tier (docs: the QA plan's tiers A–D).

    python scripts/qa.py              run the tests under coverage, then the tier report
    python scripts/qa.py --report     only the report, from the last run's .coverage
    python scripts/qa.py -- -k fetch  pass anything after -- on to pytest

Tier A is what loses money or data when wrong (fetching, storage, settling, pricing): its target is 85% of
branches. The others have no number: B is guarded by contract tests on recorded responses, C by rendering every
page, D by the model guard. A module below its tier's target is listed first.
"""
import argparse
import io
import os
import subprocess
import sys
from typing import Dict, List

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TIERS: Dict[str, Dict] = {
    'A money and data': {'target': 85, 'modules': [
        'fetch_loop.py', 'fetch_schedule.py', 'daily_snapshot.py', 'safe_io.py', 'http_polite.py',
        'espn_scraper/storage.py', 'dashboard/tracking.py', 'dashboard/models.py', 'dashboard/decisions.py',
        'backtest/calibrate.py', 'dashboard_v2/core/fetch_worker.py']},
    'B outside inputs': {'target': None, 'modules': [
        'superbet_fetcher.py', 'lineup_fetcher.py', 'name_resolver.py', 'mappings.py', 'espn_scraper/boxscore.py',
        'espn_scraper/core_api.py', 'espn_scraper/__main__.py', 'power_events.py']},
    'C what the user reads': {'target': None, 'modules': [
        'dashboard_v2/core/data.py', 'dashboard_v2/core/analysis.py', 'dashboard_v2/core/cards.py',
        'dashboard_v2/core/charts.py', 'dashboard_v2/core/freshness.py', 'dashboard_v2/core/jobs.py',
        'dashboard/reasons.py', 'dashboard/metrics.py', 'dashboard/nightly.py', 'dashboard/loaders.py',
        'dashboard/news.py', 'dashboard/whatif.py']},
    'D research': {'target': None, 'modules': ['backtest/']},
}


def _covered(cov, file: str):
    """(% of lines and branches covered, lines, lines missed) of one measured file."""
    pct = cov.report(include=[file], file=io.StringIO())
    _, statements, _, missing, _ = cov.analysis2(file)
    return pct, len(statements), len(missing)


def report() -> int:
    import coverage
    cov = coverage.Coverage(data_file=os.path.join(ROOT, '.coverage'), config_file=os.path.join(ROOT, '.coveragerc'))
    cov.load()
    measured = {os.path.relpath(f, ROOT).replace(os.sep, '/'): f for f in cov.get_data().measured_files()}
    below = 0
    for tier, spec in TIERS.items():
        rows: List = []
        for module in spec['modules']:
            paths = [p for p in measured if p == module or (module.endswith('/') and p.startswith(module))] \
                or ([module] if os.path.exists(os.path.join(ROOT, module)) else [])
            for path in paths:
                if path not in measured:
                    rows.append((path, 0.0, 'never imported'))
                    continue
                pct, lines, missed = _covered(cov, measured[path])
                rows.append((path, pct, f"{lines} lines, {missed} never run"))
        target = spec['target']
        rows.sort(key=lambda r: r[1])
        print(f"\n{tier}" + (f" (target {target}%)" if target else ""))
        for path, pct, note in rows:
            flag = '  below' if target and pct < target else ''
            below += bool(flag)
            print(f"  {pct:5.1f}%  {path:<38} {note}{flag}")
    print(f"\n{below} tier A module(s) below target" if below else "\nevery tier A module meets its target")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--report', action='store_true', help="only the report of the last run")
    args, rest = parser.parse_known_args()
    if not args.report:
        rest = [a for a in rest if a != '--']
        run = subprocess.run([sys.executable, '-m', 'coverage', 'run', '--rcfile=.coveragerc', '-m', 'pytest', '-q',
                              *rest], cwd=ROOT)
        if run.returncode not in (0, 1):                  # 1 = some tests failed: still worth the report
            return run.returncode
    return report()


if __name__ == '__main__':
    sys.exit(main())
