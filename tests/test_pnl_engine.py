"""Tests for the PnL engine and the break detector.

These are the checks that let you stand behind the numbers: the attribution
has to tie out to the penny, and the reconciler has to recover every issue
the generator seeded.
"""

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from midoffice import commentary, generate_data, ipv, pnl_engine, reconciliation  # noqa: E402


def _build():
    instruments = pd.DataFrame([vars(i) for i in generate_data.UNIVERSE])
    data = generate_data.generate(out_dir="data_test", seed=generate_data.SEED)
    return instruments, data


def test_attribution_ties_out():
    """Drivers must sum to total PnL for every instrument.

    The published columns are rounded to the cent, so up to ~2 cents of
    rounding noise can accumulate across the four drivers. The economic
    residual is zero by construction; this gate just confirms the rounding
    stays within a couple of cents.
    """
    _, data = _build()
    pnl = pnl_engine.compute_pnl(
        data["instruments"], data["positions"], data["market"], data["trades"]
    )
    assert (pnl.residual_usd.abs() <= 0.02).all(), pnl[pnl.residual_usd.abs() > 0.02]


def test_total_equals_first_principles():
    """Recompute total a second way (cash + mark) and confirm agreement."""
    _, data = _build()
    pnl = pnl_engine.compute_pnl(
        data["instruments"], data["positions"], data["market"], data["trades"]
    ).set_index("instrument_id")

    inst = data["instruments"].set_index("instrument_id")
    pos = data["positions"].set_index("instrument_id")
    md = data["market"].set_index("instrument_id")
    tr = data["trades"]

    for iid in inst.index:
        mult = inst.loc[iid, "multiplier"]
        q0 = pos.loc[iid, "sod_qty"]
        pp, pc = md.loc[iid, "prior_price"], md.loc[iid, "close_price"]
        fx_p, fx_c = md.loc[iid, "prior_fx"], md.loc[iid, "close_fx"]
        leg = tr[tr.instrument_id == iid]
        dq = leg.qty.sum()
        notional = (leg.qty * leg.price).sum()
        fees = leg.fee.sum()
        q1 = q0 + dq
        expected = (
            q1 * pc * mult * fx_c
            - q0 * pp * mult * fx_p
            - notional * mult * fx_c
            - fees * fx_c
        )
        assert abs(expected - pnl.loc[iid, "total_pnl_usd"]) < 0.05, iid


def test_reconciler_recovers_seeded_issues():
    """Every seeded discrepancy should be flagged and correctly root-caused."""
    _, data = _build()
    pnl = pnl_engine.compute_pnl(
        data["instruments"], data["positions"], data["market"], data["trades"]
    )
    recon = reconciliation.reconcile(pnl, data["fo_pnl"]).set_index("instrument_id")
    truth = data["ground_truth"].set_index("instrument_id")

    for iid, row in truth.iterrows():
        assert recon.loc[iid, "is_break"], f"{iid} break not detected"
        assert recon.loc[iid, "likely_cause"] == row["issue_type"], (
            f"{iid}: got {recon.loc[iid, 'likely_cause']}, expected {row['issue_type']}"
        )


def test_clean_lines_not_flagged():
    """Instruments with no seeded issue should reconcile within tolerance."""
    _, data = _build()
    pnl = pnl_engine.compute_pnl(
        data["instruments"], data["positions"], data["market"], data["trades"]
    )
    recon = reconciliation.reconcile(pnl, data["fo_pnl"]).set_index("instrument_id")
    seeded = set(data["ground_truth"].instrument_id)
    for iid in recon.index:
        if iid not in seeded:
            assert not recon.loc[iid, "is_break"], f"{iid} flagged but should be clean"


def test_ipv_recovers_seeded_marks():
    """Every seeded mark-quality issue should be flagged by IPV."""
    _, data = _build()
    findings = ipv.run_ipv(data["instruments"], data["market"])
    truth = data["ground_truth_ipv"]
    for _, row in truth.iterrows():
        hit = findings[
            (findings.instrument_id == row["instrument_id"])
            & (findings.check == row["check"])
        ]
        assert len(hit), f"IPV missed {row['instrument_id']} / {row['check']}"


def test_missing_close_price_blocks_pnl():
    """A missing close must stop publication rather than vanish from totals."""
    _, data = _build()
    market = data["market"].copy()
    iid = market.loc[0, "instrument_id"]
    market.loc[0, "close_price"] = np.nan

    try:
        pnl_engine.compute_pnl(
            data["instruments"], data["positions"], market, data["trades"]
        )
    except ValueError as exc:
        message = str(exc)
        assert "PnL blocked" in message
        assert iid in message
        assert "close_price" in message
    else:
        raise AssertionError("Missing close price did not block PnL publication")

    findings = ipv.run_ipv(data["instruments"], market)
    finding = findings[
        (findings.instrument_id == iid) & (findings.check == "missing_price")
    ]
    assert len(finding) == 1
    assert "official PnL is blocked" in finding.iloc[0].detail


def test_ai_commentary_is_optional_and_non_authoritative():
    """An AI draft may follow, but can never replace, the official note."""
    _, data = _build()
    pnl = pnl_engine.compute_pnl(
        data["instruments"], data["positions"], data["market"], data["trades"]
    )
    findings = ipv.run_ipv(data["instruments"], data["market"])
    recon = reconciliation.reconcile(pnl, data["fo_pnl"])
    stats = reconciliation.break_stats(recon)
    official = commentary.render_template(pnl, findings, recon, stats)

    original = commentary.render_llm
    commentary.render_llm = lambda *_args: "AI wording draft."
    try:
        combined = commentary.write_commentary(
            pnl, findings, recon, stats, use_llm=True
        )
    finally:
        commentary.render_llm = original

    assert combined.startswith(official)
    assert "Optional AI commentary draft — non-authoritative" in combined
    assert combined.endswith("AI wording draft.")


if __name__ == "__main__":
    test_attribution_ties_out()
    test_total_equals_first_principles()
    test_reconciler_recovers_seeded_issues()
    test_clean_lines_not_flagged()
    test_ipv_recovers_seeded_marks()
    test_missing_close_price_blocks_pnl()
    test_ai_commentary_is_optional_and_non_authoritative()
    print("All tests passed.")
