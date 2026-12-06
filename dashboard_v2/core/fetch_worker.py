"""Moved to nba_core.fetch_worker, shared with dashboard v3. This name stays so v2 and its tests import it unchanged: it is
the same module object (monkeypatching core.fetch_worker patches nba_core.fetch_worker)."""
import sys

from nba_core import fetch_worker as _shared

sys.modules[__name__] = _shared
