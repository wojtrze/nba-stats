from dashboard_v3.lab import backtest_view
from dashboard_v3.lab.state import language
from dashboard_v3.lab.ui import page_header
from i18n import t

page_header(t('bt.title', language()), t('bt.purpose', language()))
backtest_view.render()
