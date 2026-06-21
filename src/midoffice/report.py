"""Assemble the daily PnL pack.

Writes two artefacts to the output directory:

  * daily_pnl_pack.xlsx   a workbook with summary, attribution, IPV, and
                          reconciliation tabs (the working file for the desk)
  * daily_pnl_note.md     the narrative plus the headline tables (the read)
"""

from __future__ import annotations

import os

import pandas as pd


def write_excel(path, summary, pnl, ipv_findings, recon):
    with pd.ExcelWriter(path, engine="openpyxl") as xl:
        summary.to_excel(xl, sheet_name="Summary")
        pnl.to_excel(xl, sheet_name="Attribution", index=False)
        (ipv_findings if len(ipv_findings) else pd.DataFrame(
            [{"instrument_id": "-", "check": "none", "severity": "-",
              "detail": "No valuation exceptions."}]
        )).to_excel(xl, sheet_name="IPV", index=False)
        recon.to_excel(xl, sheet_name="Reconciliation", index=False)


def write_markdown(path, asof, commentary, summary, recon, ipv_findings):
    breaks = recon[recon.is_break]
    lines = [f"# Daily PnL Pack, {asof}", ""]
    lines += ["## Commentary", "", commentary, ""]

    lines += ["## PnL attribution (firm, USD)", ""]
    lines += ["| Driver | USD |", "| --- | ---: |"]
    label = {
        "price_pnl_usd": "Holding / price",
        "trade_pnl_usd": "Intraday trading",
        "fx_pnl_usd": "FX",
        "fees_usd": "Fees",
        "total_pnl_usd": "Total",
    }
    for k in ["price_pnl_usd", "trade_pnl_usd", "fx_pnl_usd", "fees_usd", "total_pnl_usd"]:
        v = float(summary.loc[k, "usd"])
        lines.append(f"| {label[k]} | {v:,.0f} |")
    lines.append("")

    lines += ["## Reconciliation breaks", ""]
    if len(breaks):
        lines += [
            "| Priority | Instrument | Independent | Front office | Break | Likely cause |",
            "| --- | --- | ---: | ---: | ---: | --- |",
        ]
        for _, b in breaks.iterrows():
            lines.append(
                f"| {b.priority} | {b.instrument_id} | {b.mo_pnl_usd:,.0f} | "
                f"{b.fo_pnl_usd:,.0f} | {b.break_usd:,.0f} | {b.likely_cause} |"
            )
    else:
        lines.append("None above tolerance.")
    lines.append("")

    lines += ["## Valuation (IPV) exceptions", ""]
    if len(ipv_findings):
        lines += ["| Severity | Instrument | Check | Detail |", "| --- | --- | --- | --- |"]
        for _, r in ipv_findings.iterrows():
            lines.append(f"| {r.severity} | {r.instrument_id} | {r.check} | {r.detail} |")
    else:
        lines.append("None.")
    lines.append("")

    with open(path, "w") as fh:
        fh.write("\n".join(lines))


def write_pack(out_dir, asof, commentary, summary, pnl, ipv_findings, recon):
    os.makedirs(out_dir, exist_ok=True)
    xlsx = os.path.join(out_dir, "daily_pnl_pack.xlsx")
    md = os.path.join(out_dir, "daily_pnl_note.md")
    write_excel(xlsx, summary, pnl, ipv_findings, recon)
    write_markdown(md, asof, commentary, summary, recon, ipv_findings)
    return {"xlsx": xlsx, "md": md}
