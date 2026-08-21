"""Independent price verification (IPV).

Before you trust a PnL number you have to trust the marks behind it. This
module runs the basic valuation controls a middle office applies to the
close: it checks each mark against an independent reference, looks for
stale or missing prices, screens for outsized daily moves, and measures
quoted spreads. Each finding carries a severity so the report can lead
with what matters.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# Tolerances. In production these would be per asset class and owned by a
# valuation committee; they are centralised here so they are easy to audit.
REFERENCE_TOL_BPS = 25          # mark vs independent reference
MOVE_THRESHOLD = {"equity": 0.06, "future": 0.05, "option": 0.35}
SPREAD_TOL_BPS = {"equity": 15, "future": 8, "option": 400}


def run_ipv(instruments: pd.DataFrame, market: pd.DataFrame) -> pd.DataFrame:
    inst = instruments.set_index("instrument_id")
    rows = []

    for _, r in market.iterrows():
        iid = r["instrument_id"]
        asset_class = inst.loc[iid, "asset_class"]
        pp = float(r["prior_price"])
        pc = r["close_price"]
        ref = r["reference_price"]
        bid = r["bid"]
        ask = r["ask"]

        # Missing mark.
        if pd.isna(pc):
            rows.append(_finding(iid, "missing_price", "high",
                        "No close mark supplied; official PnL is blocked until an "
                        "approved mark is supplied."))
            continue

        pc = float(pc)

        # Reference deviation.
        if not pd.isna(ref) and ref:
            dev_bps = abs(pc - float(ref)) / float(ref) * 1e4
            if dev_bps > REFERENCE_TOL_BPS:
                rows.append(_finding(
                    iid, "reference_deviation",
                    "high" if dev_bps > 3 * REFERENCE_TOL_BPS else "medium",
                    f"Mark is {dev_bps:.0f} bps from the independent reference "
                    f"(tolerance {REFERENCE_TOL_BPS} bps)."))

        # Stale mark: explicit flag or an exactly unchanged price.
        if bool(r.get("is_stale", False)) or pc == pp:
            rows.append(_finding(iid, "stale_price", "medium",
                        "Close equals prior close; mark may not have refreshed."))

        # Outsized daily move.
        move = abs(pc / pp - 1.0) if pp else 0.0
        thr = MOVE_THRESHOLD.get(asset_class, 0.10)
        if move > thr:
            rows.append(_finding(
                iid, "price_move_outlier",
                "high" if move > 2 * thr else "medium",
                f"Daily move {move * 100:.1f}% exceeds the {thr * 100:.0f}% "
                f"daily-move screen ({asset_class})."))

        # Quoted spread.
        if not pd.isna(bid) and not pd.isna(ask) and ask > 0:
            mid = (float(bid) + float(ask)) / 2
            if mid > 0:
                spread_bps = (float(ask) - float(bid)) / mid * 1e4
                tol = SPREAD_TOL_BPS.get(asset_class, 50)
                if spread_bps > tol:
                    rows.append(_finding(
                        iid, "wide_spread", "low",
                        f"Quoted spread {spread_bps:.0f} bps is wide for "
                        f"{asset_class} (tolerance {tol} bps); mark is less reliable."))
                if float(bid) > float(ask):
                    rows.append(_finding(iid, "crossed_market", "high",
                                "Bid is above ask; quote is crossed."))

    cols = ["instrument_id", "check", "severity", "detail"]
    if not rows:
        return pd.DataFrame(columns=cols)
    out = pd.DataFrame(rows)[cols]
    order = {"high": 0, "medium": 1, "low": 2}
    return out.sort_values(
        by="severity", key=lambda s: s.map(order)
    ).reset_index(drop=True)


def _finding(instrument_id, check, severity, detail):
    return {
        "instrument_id": instrument_id,
        "check": check,
        "severity": severity,
        "detail": detail,
    }
