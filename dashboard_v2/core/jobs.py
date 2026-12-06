"""Moved to nba_core.jobs, shared with dashboard v3. v2's own caches are cleared after a run, as before."""
from nba_core.jobs import (RUN_LOG, RUN_LOG_COLUMNS, last_runs, log_run, recent_runs, run, snapshot_command,  # noqa: F401
                           stats_command, summary_line)
from nba_core import jobs as _shared

from core.data import clear_live, clear_stats


def update_stats(**options) -> int:
    return _shared.update_stats(on_done=clear_stats, **options)


def save_snapshot(tomorrow: bool = False) -> int:
    return _shared.save_snapshot(tomorrow, on_done=clear_live)
