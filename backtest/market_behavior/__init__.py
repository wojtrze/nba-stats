"""Research experiment: do Superbet's offer exposure of a player and his unusual last game carry information about
his PTS line beyond Superbet's own price? Offline, on the saved snapshots only; nothing here changes the
production model, its calibration, the decisions or the stakes.

    python -m backtest.market_behavior              # writes data/backtest/market_behavior/v1/

See backtest/market_behavior/config.py for every frozen choice and README section 7 for how to read the report.
"""
import backtest  # noqa: F401  (puts dashboard/ on the path)
