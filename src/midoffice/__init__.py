"""Middle-office PnL & valuation toolkit.

A small, auditable pipeline that mirrors the daily work of a prop-firm
middle office: compute an independent EOD PnL, attribute it to drivers,
validate the marks, reconcile against the front-office estimate, and
write a leadership-ready commentary.
"""

__version__ = "0.1.0"

BASE_CCY = "USD"
