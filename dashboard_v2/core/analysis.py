"""Moved to nba_core.analysis, shared with dashboard v3. This name stays so v2 and its tests import it unchanged: it is
the same module object (monkeypatching core.analysis patches nba_core.analysis)."""
import sys

from nba_core import analysis as _shared

sys.modules[__name__] = _shared
