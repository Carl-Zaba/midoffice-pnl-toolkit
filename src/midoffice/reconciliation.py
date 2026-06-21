"""Front-office vs middle-office PnL reconciliation.

This is the heart of the daily job: take the front-office PnL estimate,
compare it line by line to the independent calc, and flag every gap above
tolerance as a break.

The part worth attention is root-causing. Rather than eyeball each break,
the reconciler reconstructs what the front-office number *would* have been
under a set of common mistakes (a stale mark, a dropped trade, a wrong
multiplier, an un-revalued FX leg, an inverted sign). Whichever
reconstruction lands on the reported figure is the most likely cause. That
turns "there is a $43k break on ES" into "ES looks like a 25x vs 50x point
value error" without a human guessing.
"""

from __future__ import annotations

import pandas as pd

# A break is material if it clears either gate. The absolute floor stops a
# pile of rounding noise; the relative gate catches small books with large
# percentage errors.
ABS_TOLERANCE_USD = 1_000.0
REL_TOLERANCE = 0.02       # 2% of the gross PnL on the line
MATCH_TOL_USD = 50.0       # how close a reconstruction must land to "explain"


def reconcile(pnl: pd.DataFrame, fo_pnl: pd.DataFrame) -> pd.DataFrame:
    mo = pnl.set_index("instrument_id")
    fo = fo_pnl.set_index("instrument_id")

    rows = []
    for iid in mo.index:
        mo_total = float(mo.loc[iid, "total_pnl_usd"])
        fo_total = float(fo.loc[iid, "fo_pnl_usd"]) if iid in fo.index else 0.0
        diff = round(fo_total - mo_total, 2)

        gross = max(abs(mo_total), abs(fo_total), 1.0)
        material = abs(diff) >= ABS_TOLERANCE_USD or abs(diff) / gross >= REL_TOLERANCE

        cause, confidence = _root_cause(mo.loc[iid], fo_total, diff)
        priority = _priority(abs(diff), material, cause)

        rows.append(
            {
                "instrument_id": iid,
                "mo_pnl_usd": round(mo_total, 2),
                "fo_pnl_usd": round(fo_total, 2),
                "break_usd": diff,
                "is_break": bool(material),
                "likely_cause": cause if material else "none",
                "confidence": confidence if material else "",
                "priority": priority,
            }
        )

    out = pd.DataFrame(rows)
    order = {"P1": 0, "P2": 1, "P3": 2, "ok": 3}
    return out.sort_values(by="priority", key=lambda s: s.map(order)).reset_index(drop=True)


def _root_cause(mo_row, fo_total, diff):
    """Reconstruct the FO figure under common error modes and pick the match."""
    total = float(mo_row["total_pnl_usd"])
    price = float(mo_row["price_pnl_usd"])
    trade = float(mo_row["trade_pnl_usd"])
    fx = float(mo_row["fx_pnl_usd"])

    candidates = {
        "stale_mark": total - price,            # holding PnL dropped
        "missed_trade": total - trade,          # a fill dropped
        "fx_revaluation": total - fx,           # FX leg dropped
        "wrong_multiplier": total * 0.5,        # half point value
        "sign_error": -total,                   # inverted position
    }

    best, best_gap = None, None
    for name, reconstructed in candidates.items():
        gap = abs(reconstructed - fo_total)
        if best_gap is None or gap < best_gap:
            best, best_gap = name, gap

    if best_gap is not None and best_gap <= MATCH_TOL_USD:
        return best, "high"
    # No clean reconstruction: leave it for an analyst, but still rank it.
    return "unexplained", "low"


def _priority(abs_break, material, cause):
    if not material:
        return "ok"
    if cause == "unexplained" or abs_break >= 25_000:
        return "P1"
    if abs_break >= 5_000:
        return "P2"
    return "P3"


def break_stats(recon: pd.DataFrame) -> dict:
    breaks = recon[recon.is_break]
    return {
        "n_lines": int(len(recon)),
        "n_breaks": int(len(breaks)),
        "gross_break_usd": round(float(breaks.break_usd.abs().sum()), 2),
        "net_break_usd": round(float(breaks.break_usd.sum()), 2),
        "n_unexplained": int((breaks.likely_cause == "unexplained").sum()),
    }
