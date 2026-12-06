"""The shared, non-rendering code of the dashboards: dashboard v3 imports only this package and its own.

dashboard/ holds the model, pricing, calibration and settlement as flat modules (metrics, models, decisions, ...) that
import each other by bare name. This file is the one place that makes them importable: it puts the repository root
and dashboard/ on sys.path, once, so `from nba_core import pricing_contract` works from any entry point (a
Streamlit app, a test, a backtest script) without that app setting up paths of its own.

Modules here:
  pricing_contract  the one pathway for probability, PMF, break-even, tax and expected return (dashboard v3)
  freshness         how fresh each data source is (moved from dashboard_v2/core; v2 imports it under its old name)
  fetch_worker      the scheduled fetches as a background thread (moved from dashboard_v2/core)
  analysis          v2's extra settled-line calculations (moved from dashboard_v2/core)
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DASHBOARD = os.path.join(ROOT, 'dashboard')
for _path in (DASHBOARD, ROOT):
    if _path not in sys.path:
        sys.path.append(_path)
