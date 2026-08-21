"""Daily PnL commentary.

The numeric work is done by the time we get here; this module turns the
attribution, the IPV findings, and the reconciliation into the short
narrative a desk head actually reads at 7am.

Design choice worth defending in an interview: the official commentary is
always rendered deterministically from the controlled calculations. A language
model can optionally produce a clearly labelled, non-authoritative wording
draft for human review. The draft never replaces the official note and is not
a control output. If no API key is present, the pipeline is unchanged.
"""

from __future__ import annotations

import os

import pandas as pd

CAUSE_PHRASING = {
    "stale_mark": "a stale mark (the prior close was carried forward)",
    "missed_trade": "an intraday fill missing from the front-office blotter",
    "wrong_multiplier": "an incorrect contract multiplier",
    "fx_revaluation": "an FX revaluation the front office did not apply",
    "sign_error": "an inverted position sign",
    "unexplained": "no single reconstruction matched; needs analyst review",
}


def _facts(pnl, ipv_findings, recon, stats) -> dict:
    drivers = (
        pnl[["price_pnl_usd", "trade_pnl_usd", "fx_pnl_usd", "fees_usd"]]
        .sum()
        .round(0)
        .to_dict()
    )
    total = round(float(pnl.total_pnl_usd.sum()), 0)
    breaks = recon[recon.is_break].copy()
    return {
        "total_pnl": total,
        "drivers": drivers,
        "stats": stats,
        "breaks": breaks.to_dict("records"),
        "high_ipv": ipv_findings[ipv_findings.severity == "high"].to_dict("records")
        if len(ipv_findings)
        else [],
    }


def render_template(pnl, ipv_findings, recon, stats) -> str:
    """Deterministic narrative. Always available, no dependencies."""
    f = _facts(pnl, ipv_findings, recon, stats)
    d = f["drivers"]

    def usd(x):
        return f"${x:,.0f}"

    lines = []
    lines.append(
        f"Firm PnL for the day was {usd(f['total_pnl'])}. The result was driven "
        f"by holding PnL of {usd(d['price_pnl_usd'])}, intraday trading of "
        f"{usd(d['trade_pnl_usd'])}, FX of {usd(d['fx_pnl_usd'])}, and fees of "
        f"{usd(d['fees_usd'])}."
    )

    s = f["stats"]
    if s["n_breaks"]:
        lines.append(
            f"Reconciliation against the front-office estimate surfaced "
            f"{s['n_breaks']} break(s) across {s['n_lines']} lines, "
            f"{usd(s['gross_break_usd'])} gross and {usd(s['net_break_usd'])} net. "
            f"{s['n_unexplained']} remain unexplained after automated root-cause."
        )
        for b in f["breaks"]:
            cause = CAUSE_PHRASING.get(b["likely_cause"], b["likely_cause"])
            lines.append(
                f"  [{b['priority']}] {b['instrument_id']}: break of "
                f"{usd(b['break_usd'])} ({b['mo_pnl_usd']:,.0f} independent vs "
                f"{b['fo_pnl_usd']:,.0f} front office); likely {cause}."
            )
    else:
        lines.append("Front-office and independent PnL reconciled within tolerance.")

    if f["high_ipv"]:
        items = ", ".join(
            f"{x['instrument_id']} ({x['check']})" for x in f["high_ipv"]
        )
        lines.append(f"Valuation control flagged high-severity marks: {items}.")
    else:
        lines.append("No high-severity valuation exceptions on the close.")

    return "\n".join(lines)


def render_llm(pnl, ipv_findings, recon, stats) -> str | None:
    """Optional: produce a non-authoritative wording draft with Claude.

    Returns None on any failure so the caller omits the optional draft. The
    model is given the facts and asked only to phrase them, but its output is
    deliberately treated as untrusted text and never replaces the official
    deterministic commentary.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return None
    try:
        import json

        import anthropic

        facts = _facts(pnl, ipv_findings, recon, stats)
        client = anthropic.Anthropic(api_key=api_key)
        prompt = (
            "You are a middle-office analyst writing the morning PnL note for a "
            "prop trading desk. Use ONLY the facts in the JSON below. Do not "
            "invent or alter any number. Write three short paragraphs: the PnL "
            "result and its drivers; the reconciliation breaks ranked by "
            "priority with their likely cause; and valuation control findings. "
            "Plain, direct, no filler.\n\n"
            f"FACTS:\n{json.dumps(facts, default=str, indent=2)}"
        )
        msg = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=700,
            messages=[{"role": "user", "content": prompt}],
        )
        return msg.content[0].text.strip()
    except Exception:
        return None


def write_commentary(pnl, ipv_findings, recon, stats, use_llm: bool = True) -> str:
    official = render_template(pnl, ipv_findings, recon, stats)
    if use_llm:
        draft = render_llm(pnl, ipv_findings, recon, stats)
        if draft:
            return (
                official
                + "\n\n---\n\n"
                + "## Optional AI commentary draft — non-authoritative\n\n"
                + "For wording assistance only. This draft is not a control output "
                + "and must be reviewed against the deterministic commentary above.\n\n"
                + draft
            )
    return official
