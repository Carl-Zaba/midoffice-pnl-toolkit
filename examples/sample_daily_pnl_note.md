# Daily PnL Pack, 2026-06-15

## Commentary

Firm PnL for the day was $77,743. The result was driven by holding PnL of $73,784, intraday trading of $1,592, FX of $2,378, and fees of $-11.
Reconciliation against the front-office estimate surfaced 5 break(s) across 10 lines, $76,888 gross and $39,748 net. 0 remain unexplained after automated root-cause.
  [P1] FUT_ES: break of $51,128 (-102,255 independent vs -51,128 front office); likely an incorrect contract multiplier.
  [P2] EQ_MSFT: break of $-18,570 (19,542 independent vs 972 front office); likely a stale mark (the prior close was carried forward).
  [P2] EQ_JPM: break of $5,421 (-2,710 independent vs 2,710 front office); likely an inverted position sign.
  [P3] EQ_NVDA: break of $75 (-3,336 independent vs -3,261 front office); likely an intraday fill missing from the front-office blotter.
  [P3] EQ_SAP: break of $1,695 (2,391 independent vs 4,085 front office); likely an FX revaluation the front office did not apply.
Valuation control flagged high-severity marks: OPT_AAPL_C (reference_deviation).

## PnL attribution (firm, USD)

| Driver | USD |
| --- | ---: |
| Holding / price | 73,784 |
| Intraday trading | 1,592 |
| FX | 2,378 |
| Fees | -11 |
| Total | 77,743 |

## Reconciliation breaks

| Priority | Instrument | Independent | Front office | Break | Likely cause |
| --- | --- | ---: | ---: | ---: | --- |
| P1 | FUT_ES | -102,255 | -51,128 | 51,128 | wrong_multiplier |
| P2 | EQ_MSFT | 19,542 | 972 | -18,570 | stale_mark |
| P2 | EQ_JPM | -2,710 | 2,710 | 5,421 | sign_error |
| P3 | EQ_NVDA | -3,336 | -3,261 | 75 | missed_trade |
| P3 | EQ_SAP | 2,391 | 4,085 | 1,695 | fx_revaluation |

## Valuation (IPV) exceptions

| Severity | Instrument | Check | Detail |
| --- | --- | --- | --- |
| high | OPT_AAPL_C | reference_deviation | Mark is 93 bps from the independent reference (tolerance 25 bps). |
| medium | EQ_AAPL | stale_price | Close equals prior close; mark may not have refreshed. |
| medium | EQ_ASML | price_move_outlier | Daily move 7.0% exceeds the 6% daily-move screen (equity). |
