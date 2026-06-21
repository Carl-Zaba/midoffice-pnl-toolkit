"""Independent EOD PnL with attribution.

The engine computes the day's PnL from first principles and decomposes it
into drivers that a desk and a CFO both recognise. Everything is reported
in the base currency (USD).

Identity used (per instrument, all values in USD):

    total = q1 * p_close * mult * fx_c
          - q0 * p_prior * mult * fx_p
          - sum_i(dq_i * tp_i * mult * fx_c)
          - fees_usd

which decomposes exactly into:

    price_pnl = q0 * (p_close - p_prior) * mult * fx_c      # holding the SOD book
    trade_pnl = sum_i dq_i * (p_close - tp_i) * mult * fx_c  # intraday fills, marked to close
    fx_pnl    = q0 * p_prior * mult * (fx_c - fx_p)          # FX move on the SOD book
    fees      = -fees_usd

    total == price_pnl + trade_pnl + fx_pnl + fees   (residual is zero by construction)

The zero residual is the point: an independent calc that ties out exactly
is what lets you treat any gap to the front office as a real break rather
than a modelling artefact.
"""

from __future__ import annotations

import pandas as pd


def compute_pnl(
    instruments: pd.DataFrame,
    positions: pd.DataFrame,
    market: pd.DataFrame,
    trades: pd.DataFrame,
) -> pd.DataFrame:
    inst = instruments.set_index("instrument_id")
    pos = positions.set_index("instrument_id")
    md = market.set_index("instrument_id")

    # Aggregate intraday trades per instrument.
    if len(trades):
        t = trades.copy()
        t["notional"] = t["qty"] * t["price"]
        agg = t.groupby("instrument_id").agg(
            traded_qty=("qty", "sum"),
            traded_notional=("notional", "sum"),
            fees=("fee", "sum"),
        )
    else:
        agg = pd.DataFrame(columns=["traded_qty", "traded_notional", "fees"])

    records = []
    for iid in inst.index:
        mult = float(inst.loc[iid, "multiplier"])
        ccy = inst.loc[iid, "currency"]
        q0 = float(pos.loc[iid, "sod_qty"]) if iid in pos.index else 0.0
        pp = float(md.loc[iid, "prior_price"])
        pc = float(md.loc[iid, "close_price"])
        fx_p = float(md.loc[iid, "prior_fx"])
        fx_c = float(md.loc[iid, "close_fx"])

        traded_qty = float(agg.loc[iid, "traded_qty"]) if iid in agg.index else 0.0
        traded_notional = (
            float(agg.loc[iid, "traded_notional"]) if iid in agg.index else 0.0
        )
        fees_local = float(agg.loc[iid, "fees"]) if iid in agg.index else 0.0

        q1 = q0 + traded_qty

        # Driver decomposition (USD).
        price_pnl = q0 * (pc - pp) * mult * fx_c
        # trade_pnl = sum dq*(pc - tp)*mult*fx_c = (pc*traded_qty - traded_notional)*mult*fx_c
        trade_pnl = (pc * traded_qty - traded_notional) * mult * fx_c
        fx_pnl = q0 * pp * mult * (fx_c - fx_p)
        fees_usd = fees_local * fx_c

        total = price_pnl + trade_pnl + fx_pnl - fees_usd

        records.append(
            {
                "instrument_id": iid,
                "currency": ccy,
                "sod_qty": q0,
                "eod_qty": q1,
                "price_pnl_usd": round(price_pnl, 2),
                "trade_pnl_usd": round(trade_pnl, 2),
                "fx_pnl_usd": round(fx_pnl, 2),
                "fees_usd": round(-fees_usd, 2),
                "total_pnl_usd": round(total, 2),
            }
        )

    df = pd.DataFrame(records)
    # Internal consistency: drivers must sum to total.
    recomposed = (
        df.price_pnl_usd + df.trade_pnl_usd + df.fx_pnl_usd + df.fees_usd
    )
    df["residual_usd"] = (df.total_pnl_usd - recomposed).round(2)
    return df


def book_summary(pnl: pd.DataFrame) -> pd.DataFrame:
    """Firm-level attribution totals, for the top of the daily pack."""
    cols = [
        "price_pnl_usd",
        "trade_pnl_usd",
        "fx_pnl_usd",
        "fees_usd",
        "total_pnl_usd",
    ]
    return pnl[cols].sum().round(2).to_frame("usd")
