"""Moved to nba_core.freshness, shared with dashboard v3. This name stays so v2 and its tests import it unchanged: it is
the same module object (monkeypatching core.freshness patches nba_core.freshness)."""
import sys

from nba_core import freshness as _shared

sys.modules[__name__] = _shared
