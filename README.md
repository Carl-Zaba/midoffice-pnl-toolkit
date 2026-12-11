# Middle-Office PnL & Valuation Toolkit

A small, auditable pipeline that reproduces the core of a prop-firm middle-office morning: compute an independent end-of-day PnL, attribute it to drivers, verify the marks behind it, reconcile the result against the front-office estimate, root-cause every break, and write the note that lands on a desk head's screen at 7am.

It runs end to end on synthetic data with one command and no API key. The official commentary is deterministic. A language model can optionally produce a clearly labelled, non-authoritative wording draft for human review, but it never replaces a control output and the numbers never depend on a network call.

> Built as a portfolio piece by a financial-operations candidate targeting middle-office / PnL & valuation roles. The data is synthetic and the marks are illustrative. The point is the workflow and the controls, not the prices.

<p align="center">
  <img src="docs/demo.gif" width="760" alt="Running the full pipeline: independent PnL, five breaks root-caused, one valuation flag, and the pack written to output/">
</p>

## Why this exists

Most "AI in finance" demos either bolt a chatbot onto a spreadsheet or ask a model to do arithmetic it cannot be trusted to do. Middle-office work is the opposite of that: the numbers have to be exact, reproducible, and defensible to an auditor. So this project draws a hard line:

- **The judgement is deterministic.** Which marks are suspect, which breaks are material, and what most likely caused each break are all decided by explicit, testable logic.
- **The language model only drafts expression.** The controlled facts and official commentary are deterministic. If enabled, Claude receives those facts and produces a separate wording draft labelled optional and non-authoritative; the output must be reviewed and is never used as a control result.

That split is the thesis of the project: AI earns its place in operations by reducing writing toil, not by being trusted with the ledger.

## What it does, in order

1. **Generate** a one-day book: ten instruments across US equities, two European names (for FX), index futures, and listed options, with start-of-day positions, prior and current marks, intraday fills, and a front-office PnL estimate.
2. **Compute PnL** independently and attribute it to four drivers: holding (price), intraday trading, FX, and fees. The drivers sum to the total exactly (residual is zero by construction). Missing required marks fail closed and block publication rather than being silently excluded from the book total.
3. **Verify the marks (IPV)**: flag stale prices, moves beyond a per-asset-class screen, deviations from an independent reference, wide or crossed quotes, and missing marks, each with a severity.
4. **Reconcile** the independent PnL against the front office, flag every gap above tolerance, and **root-cause** it by reconstruction (below).
5. **Write the note**: a deterministic three-part commentary (result and drivers, ranked breaks with causes, valuation exceptions), with an optional, non-authoritative Claude wording draft appended for review.
6. **Assemble the pack**: an Excel workbook (Summary, Attribution, IPV, Reconciliation tabs) and a Markdown note.

## The idea worth a second look: root-cause by reconstruction

Finding a break is easy. Explaining it is the job. Rather than leave an analyst to eyeball a $51k gap on the ES future, the reconciler reconstructs what the front-office number *would* have been under each of the common error modes:

| Error mode | Reconstruction |
| --- | --- |
| Stale mark | total minus the holding (price) PnL |
| Missed trade | total minus the intraday trading PnL |
| FX not revalued | total minus the FX PnL |
| Wrong multiplier | total at half the point value |
| Sign error | total, inverted |

Whichever reconstruction lands on the reported figure (within a tight tolerance) is reported as the likely cause with high confidence. Anything that no reconstruction explains is escalated as `unexplained` and ranked P1, because an unexplained break is the one that should worry you. On the bundled data set the reconciler recovers all five seeded causes with zero false positives and zero unexplained.

## Example output

From the committed run (`examples/sample_daily_pnl_note.md`):

```
Firm PnL for the day was $77,743, driven by holding PnL of $73,784,
intraday trading of $1,592, FX of $2,378, and fees of -$11.

Reconciliation surfaced 5 breaks across 10 lines, $76,888 gross / $39,748 net.
  [P1] FUT_ES   break  $51,128   likely wrong contract multiplier (25x vs 50x)
  [P2] EQ_MSFT  break -$18,570   likely a stale mark (prior close carried forward)
  [P2] EQ_JPM   break   $5,421   likely an inverted position sign
  [P3] EQ_NVDA  break      $75   likely an intraday fill missing from the blotter
  [P3] EQ_SAP   break   $1,695   likely an FX revaluation the FO did not apply

Valuation control: OPT_AAPL_C mark is 93 bps off the independent reference (high).
```

## Running it

```bash
pip install -r requirements.txt

# Full pipeline (generates data on first run), templated commentary:
PYTHONPATH=src python -m midoffice.cli --regenerate --no-llm

# Optional: append a non-authoritative Claude wording draft after the official note
export ANTHROPIC_API_KEY=sk-...
PYTHONPATH=src python -m midoffice.cli --regenerate
```

Outputs land in `output/` (`daily_pnl_pack.xlsx`, `daily_pnl_note.md`). Tests:

```bash
PYTHONPATH=src python tests/test_pnl_engine.py
```

The tests cover the things you would be asked to defend: the attribution ties out for every instrument, the total agrees with an independently coded first-principles calc, missing required marks block publication, the reconciler recovers every seeded break with the right cause, clean lines are not flagged, IPV catches every seeded mark issue, and an optional AI draft cannot replace the deterministic official commentary.

## Layout

```
src/midoffice/
  generate_data.py   synthetic book, marks, trades, FO estimate, seeded issues
  pnl_engine.py      independent PnL + driver attribution (ties out exactly)
  ipv.py             independent price verification / valuation controls
  reconciliation.py  break detection + root-cause by reconstruction
  commentary.py      templated and Claude-written daily note
  report.py          Excel + Markdown pack
  cli.py             end-to-end runner
tests/               attribution, recompute, reconciliation, IPV
examples/            a committed sample pack you can open without running anything
```

## Design decisions

**One base currency, FX as an explicit driver.** Everything resolves to USD. The FX move on the start-of-day book is broken out as its own line rather than buried, because "we made money on the position but gave half of it back on the euro" is a sentence a desk head wants stated, not hidden.

**Tolerances live in one place.** The materiality gates (absolute floor and percentage of gross) and the valuation screens are constants at the top of their modules, so a reviewer can see and change the firm's risk appetite in one spot. In production these belong to a valuation committee, not a code file.

**The model is fenced out of the control output.** The official commentary is rendered from already-computed facts by deterministic code. Claude can optionally receive those facts to create a separate wording draft, but that text is explicitly non-authoritative, must be reviewed, and never replaces the official note. On any API failure the draft is simply omitted. This is the pattern I would argue for anywhere AI touches a regulated process: let it assist with phrasing, never let it decide, compute, or publish the controlled result.

## Honest limits (what is synthetic, what I would do differently)

- The data is generated, single-day, and single-book. There is no settlement, financing/repo, accruals, corporate actions, or option greeks; PnL is clean mark-to-market. Real middle-office PnL carries all of those.
- `ground_truth_issues.csv` and `ground_truth_ipv.csv` are answer keys that exist only to prove the detectors work. A real desk has no such file.
- Root-cause by reconstruction works cleanly here because each break has a single cause. Real breaks are often two errors partly offsetting; I would extend the reconciler to search combinations and report a ranked set rather than a single best match.
- In production the front-office and independent feeds would come from real systems with their own keys, timing, and trust levels, and the reconciliation would be position-and-cash, not PnL-only.

## What this demonstrates

Independent PnL and attribution, valuation controls (IPV), break investigation and root-causing, and a defensible point of view on where a language model does and does not belong in an operations process. The whole thing is small enough to read in twenty minutes and is covered by tests that assert the numbers, not just that the code runs.
