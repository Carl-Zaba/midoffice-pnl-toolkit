"""Synthetic data generator.

Produces a small but realistic prop-firm trading book for a single
business day (T-1 close to T close), then writes five input files plus a
hidden answer key. The generator deliberately seeds a handful of known
problems so the downstream toolkit has something real to catch:

  * stale_mark      front office never refreshed a mark
  * missed_trade    front office PnL omits an intraday trade
  * wrong_multiplier front office used the wrong contract multiplier
  * fx_revaluation  front office ignored the FX move on a EUR position
  * sign_error      front office booked a position the wrong way

The answer key (ground_truth_issues.csv) is written so tests and the
README can confirm the toolkit recovered every seeded issue. A real desk
would not have this file; it exists here only to prove the detector works.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np
import pandas as pd

SEED = 20260615


@dataclass
class Instrument:
    instrument_id: str
    symbol: str
    asset_class: str
    currency: str
    multiplier: float


# A compact, recognisable universe: US single-name equities, two European
# names (to exercise FX), index futures, and listed options.
UNIVERSE = [
    Instrument("EQ_AAPL", "AAPL", "equity", "USD", 1),
    Instrument("EQ_MSFT", "MSFT", "equity", "USD", 1),
    Instrument("EQ_NVDA", "NVDA", "equity", "USD", 1),
    Instrument("EQ_JPM", "JPM", "equity", "USD", 1),
    Instrument("EQ_SAP", "SAP", "equity", "EUR", 1),
    Instrument("EQ_ASML", "ASML", "equity", "EUR", 1),
    Instrument("FUT_ES", "ESU6", "future", "USD", 50),
    Instrument("FUT_NQ", "NQU6", "future", "USD", 20),
    Instrument("OPT_AAPL_C", "AAPL_240920C200", "option", "USD", 100),
    Instrument("OPT_NVDA_P", "NVDA_240920P120", "option", "USD", 100),
]

# Approximate prior-close marks for the universe (illustrative, mid-2026).
PRIOR_PRICE = {
    "EQ_AAPL": 214.50,
    "EQ_MSFT": 467.20,
    "EQ_NVDA": 131.40,
    "EQ_JPM": 205.10,
    "EQ_SAP": 188.30,
    "EQ_ASML": 905.00,
    "FUT_ES": 5980.00,
    "FUT_NQ": 21750.00,
    "OPT_AAPL_C": 18.25,
    "OPT_NVDA_P": 6.40,
}

PRIOR_FX = {"USD": 1.0, "EUR": 1.0820}
CLOSE_FX = {"USD": 1.0, "EUR": 1.0865}  # EUR strengthened ~0.4% on the day


def _daily_return(rng: np.random.Generator, asset_class: str) -> float:
    vol = {"equity": 0.012, "future": 0.009, "option": 0.060}[asset_class]
    return float(rng.normal(0.0, vol))


def generate(out_dir: str, seed: int = SEED) -> dict:
    """Generate the input data set and return a dict of DataFrames."""
    rng = np.random.default_rng(seed)
    os.makedirs(out_dir, exist_ok=True)

    instruments = pd.DataFrame([vars(i) for i in UNIVERSE])

    # ---- Start-of-day positions -------------------------------------
    rows = []
    for inst in UNIVERSE:
        lot = {"equity": 500, "future": 10, "option": 50}[inst.asset_class]
        qty = int(rng.integers(-6, 7)) * lot
        if qty == 0:
            qty = lot
        rows.append({"instrument_id": inst.instrument_id, "sod_qty": qty})
    positions = pd.DataFrame(rows)

    # ---- Market data: prior close, today's close, bid/ask, reference -
    md_rows = []
    for inst in UNIVERSE:
        pp = PRIOR_PRICE[inst.instrument_id]
        ret = _daily_return(rng, inst.asset_class)
        close = round(pp * (1 + ret), 2)
        # A consensus / reference price an IPV process would compare to.
        reference = round(close * (1 + rng.normal(0, 0.0008)), 2)
        spread_bps = {"equity": 4, "future": 2, "option": 120}[inst.asset_class]
        half = close * spread_bps / 1e4 / 2
        md_rows.append(
            {
                "instrument_id": inst.instrument_id,
                "prior_price": pp,
                "close_price": close,
                "reference_price": reference,
                "bid": round(close - half, 2),
                "ask": round(close + half, 2),
                "is_stale": False,
                "prior_fx": PRIOR_FX[inst.currency],
                "close_fx": CLOSE_FX[inst.currency],
            }
        )
    market = pd.DataFrame(md_rows)

    # ---- Seed mark-quality problems for the valuation control --------
    # These are independent of the PnL breaks below; they exist so the IPV
    # control has something real to catch. They are recorded in
    # ground_truth_ipv.csv as an answer key.
    ipv_issues = []
    mi = market.set_index("instrument_id")

    # Stale mark: AAPL close never refreshed off the prior close. We align
    # its quote and reference to the stale level so the only finding is the
    # staleness itself (the reference here represents yesterday's snapshot).
    _aapl_prior = mi.loc["EQ_AAPL", "prior_price"]
    mi.loc["EQ_AAPL", "close_price"] = _aapl_prior
    mi.loc["EQ_AAPL", "reference_price"] = _aapl_prior
    mi.loc["EQ_AAPL", "bid"] = round(_aapl_prior * (1 - 4 / 1e4 / 2), 2)
    mi.loc["EQ_AAPL", "ask"] = round(_aapl_prior * (1 + 4 / 1e4 / 2), 2)
    mi.loc["EQ_AAPL", "is_stale"] = True
    ipv_issues.append({"instrument_id": "EQ_AAPL", "check": "stale_price"})

    # Outsized move: ASML marked +7%, above the 6% equity screen. The
    # consensus reference moves with it, so this is a genuine large move to
    # investigate, not a mark-vs-reference discrepancy.
    _asml_close = round(mi.loc["EQ_ASML", "prior_price"] * 1.07, 2)
    mi.loc["EQ_ASML", "close_price"] = _asml_close
    mi.loc["EQ_ASML", "reference_price"] = round(_asml_close * 1.0003, 2)
    mi.loc["EQ_ASML", "bid"] = round(_asml_close * (1 - 4 / 1e4 / 2), 2)
    mi.loc["EQ_ASML", "ask"] = round(_asml_close * (1 + 4 / 1e4 / 2), 2)
    ipv_issues.append({"instrument_id": "EQ_ASML", "check": "price_move_outlier"})

    # Reference deviation: option mark sits ~90 bps off the consensus price.
    mi.loc["OPT_AAPL_C", "reference_price"] = round(
        mi.loc["OPT_AAPL_C", "close_price"] * (1 - 0.009), 2
    )
    ipv_issues.append({"instrument_id": "OPT_AAPL_C", "check": "reference_deviation"})

    market = mi.reset_index()
    ground_truth_ipv = pd.DataFrame(ipv_issues)

    # ---- Intraday trades --------------------------------------------
    trade_rows = []
    tid = 1000
    for inst in UNIVERSE:
        n = int(rng.integers(0, 4))
        for _ in range(n):
            lot = {"equity": 100, "future": 2, "option": 10}[inst.asset_class]
            dq = int(rng.integers(-4, 5)) * lot
            if dq == 0:
                continue
            mid = market.loc[market.instrument_id == inst.instrument_id, "close_price"].iloc[0]
            tp = round(mid * (1 + rng.normal(0, 0.004)), 2)
            fee = round(abs(dq) * inst.multiplier * 0.00002 * tp, 2)
            trade_rows.append(
                {
                    "trade_id": f"T{tid}",
                    "instrument_id": inst.instrument_id,
                    "qty": dq,
                    "price": tp,
                    "fee": fee,
                    "book": "ALPHA" if inst.asset_class != "option" else "VOL",
                }
            )
            tid += 1
    trades = pd.DataFrame(trade_rows)

    # ---- Independent (middle-office) PnL: the golden number ----------
    # This is computed by the same identity the pnl_engine uses, so the
    # front-office figures can be derived by perturbing it.
    from .pnl_engine import compute_pnl

    mo = compute_pnl(instruments, positions, market, trades)

    # ---- Front-office PnL with seeded discrepancies ------------------
    fo = mo[["instrument_id", "total_pnl_usd"]].copy()
    fo = fo.rename(columns={"total_pnl_usd": "fo_pnl_usd"})
    issues = []

    def set_fo(instrument_id, value, issue, note):
        fo.loc[fo.instrument_id == instrument_id, "fo_pnl_usd"] = round(value, 2)
        issues.append(
            {"instrument_id": instrument_id, "issue_type": issue, "note": note}
        )

    m = market.set_index("instrument_id")
    p = positions.set_index("instrument_id")
    inst_ix = instruments.set_index("instrument_id")

    # 1) Stale mark on MSFT: FO never moved the mark off prior close.
    iid = "EQ_MSFT"
    q0 = p.loc[iid, "sod_qty"]
    mult = inst_ix.loc[iid, "multiplier"]
    # FO holding PnL = 0 on the stale leg; keep only trading PnL component.
    mo_row = mo.set_index("instrument_id").loc[iid]
    fo_val = mo_row.total_pnl_usd - mo_row.price_pnl_usd
    set_fo(iid, fo_val, "stale_mark",
            "FO carried the prior close; holding PnL on the SOD position is missing.")

    # 2) Missed trade on NVDA: drop the trading PnL contribution.
    iid = "EQ_NVDA"
    if (trades.instrument_id == iid).any():
        mo_row = mo.set_index("instrument_id").loc[iid]
        fo_val = mo_row.total_pnl_usd - mo_row.trade_pnl_usd
        set_fo(iid, fo_val, "missed_trade",
                "An intraday fill is absent from the FO blotter.")

    # 3) Wrong multiplier on ES future: FO used 25 instead of 50.
    iid = "FUT_ES"
    mo_row = mo.set_index("instrument_id").loc[iid]
    fo_val = mo_row.total_pnl_usd * 0.5
    set_fo(iid, fo_val, "wrong_multiplier",
            "FO applied a 25x point value; the contract is 50x.")

    # 4) FX revaluation ignored on SAP (EUR): FO left FX flat at prior.
    iid = "EQ_SAP"
    mo_row = mo.set_index("instrument_id").loc[iid]
    fo_val = mo_row.total_pnl_usd - mo_row.fx_pnl_usd
    set_fo(iid, fo_val, "fx_revaluation",
            "FO did not revalue the EUR position for the EURUSD move.")

    # 5) Sign error on JPM: FO booked the position the wrong way.
    iid = "EQ_JPM"
    mo_row = mo.set_index("instrument_id").loc[iid]
    fo_val = -mo_row.total_pnl_usd
    set_fo(iid, fo_val, "sign_error",
            "FO has the position direction inverted.")

    ground_truth = pd.DataFrame(issues)

    # ---- Persist -----------------------------------------------------
    instruments.to_csv(os.path.join(out_dir, "instruments.csv"), index=False)
    positions.to_csv(os.path.join(out_dir, "positions_sod.csv"), index=False)
    market.to_csv(os.path.join(out_dir, "market_data.csv"), index=False)
    trades.to_csv(os.path.join(out_dir, "trades.csv"), index=False)
    fo[["instrument_id", "fo_pnl_usd"]].to_csv(
        os.path.join(out_dir, "fo_pnl.csv"), index=False
    )
    ground_truth.to_csv(
        os.path.join(out_dir, "ground_truth_issues.csv"), index=False
    )
    ground_truth_ipv.to_csv(
        os.path.join(out_dir, "ground_truth_ipv.csv"), index=False
    )

    return {
        "instruments": instruments,
        "positions": positions,
        "market": market,
        "trades": trades,
        "fo_pnl": fo,
        "ground_truth": ground_truth,
        "ground_truth_ipv": ground_truth_ipv,
    }


if __name__ == "__main__":
    import sys

    out = sys.argv[1] if len(sys.argv) > 1 else "data"
    generate(out)
    print(f"Wrote synthetic data set to {out}/")
