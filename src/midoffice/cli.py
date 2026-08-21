"""End-to-end runner.

    python -m midoffice.cli --data data --out output

Runs the full daily flow: generate (if inputs are absent) -> compute PnL
and attribution -> independent price verification -> reconcile against the
front office -> write commentary -> assemble the pack.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os

import pandas as pd

from . import commentary, generate_data, ipv, pnl_engine, reconciliation, report


def _load(data_dir):
    def rd(name):
        return pd.read_csv(os.path.join(data_dir, name))

    return (
        rd("instruments.csv"),
        rd("positions_sod.csv"),
        rd("market_data.csv"),
        rd("trades.csv"),
        rd("fo_pnl.csv"),
    )


def run(data_dir="data", out_dir="output", asof=None, use_llm=True, regenerate=False):
    asof = asof or dt.date.today().isoformat()

    if regenerate or not os.path.exists(os.path.join(data_dir, "instruments.csv")):
        generate_data.generate(data_dir)

    instruments, positions, market, trades, fo_pnl = _load(data_dir)

    pnl = pnl_engine.compute_pnl(instruments, positions, market, trades)
    summary = pnl_engine.book_summary(pnl)
    ipv_findings = ipv.run_ipv(instruments, market)
    recon = reconciliation.reconcile(pnl, fo_pnl)
    stats = reconciliation.break_stats(recon)
    note = commentary.write_commentary(pnl, ipv_findings, recon, stats, use_llm=use_llm)

    paths = report.write_pack(out_dir, asof, note, summary, pnl, ipv_findings, recon)

    print(f"As of {asof}")
    print(note)
    print(f"\nPack written:\n  {paths['xlsx']}\n  {paths['md']}")
    return {"pnl": pnl, "ipv": ipv_findings, "recon": recon, "stats": stats, "paths": paths}


def main():
    ap = argparse.ArgumentParser(description="Middle-office PnL & valuation toolkit")
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="output")
    ap.add_argument("--asof", default=None)
    ap.add_argument("--regenerate", action="store_true",
                    help="Regenerate the synthetic data set before running.")
    ap.add_argument("--no-llm", action="store_true",
                    help="Skip the optional, non-authoritative Claude wording draft.")
    args = ap.parse_args()
    run(args.data, args.out, args.asof, use_llm=not args.no_llm, regenerate=args.regenerate)


if __name__ == "__main__":
    main()
