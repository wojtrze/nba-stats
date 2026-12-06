"""dashboard v3's Lab: the research pages ported from dashboard v2 (Props, Slate, Games, Research, Player, Team,
Lineup lab, Results, Backtest, Help) and the page helpers they are built from. The pages themselves are in
dashboard_v3/views/ under their v2 file names (dashboard/components.py switches to views/results.py).

They keep v2's layout and logic; what differs is the frame: v3's sidebar (language, analysis mode), v3's PAGES
(so 'data' is Data & system) and the cost profile of v3's analysis switch. Nothing here decides a bet: the
decision pages are Tonight and Bet detail."""
