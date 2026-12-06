"""Dashboard v3: decision-first. Its pages render; the logic lives in nba_core (no Streamlit there).

    streamlit run dashboard_v3/app.py --server.port 8503

Imports are absolute (dashboard_v3.parts..., nba_core...). Its modules live in the `parts` subpackage so that no v3
module name can shadow one of dashboard/'s flat modules (Streamlit puts the script's folder first on sys.path).
"""
