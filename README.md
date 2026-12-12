# Mandate Drift Evidence Book

**A portfolio concentration alert says what crossed the line. It doesn't say why.** This case study shows how a surveillance analyst can separate passive market drift, trading-driven crossings, policy changes, repeat alerts and data problems before routing a case.

The browser evidence book is a static, dependency-free application. Open `index.html` locally to try it. Start with **Trading-driven breach** or **Market drift**, then select an issuer to see the attribution bridge. The case CSV exports the evidence shown in the explorer. The **Try a different cap** control tests the chosen issuer against an illustrative threshold without changing the recorded policy or case outcome; the CSV keeps this in separate columns on the selected issuer row. Reset restores that issuer’s recorded cap. A blocked case exports the reason but withholds exposure, valuation and scenario fields.

> Independent portfolio project. All records, issuer families, thresholds and outcomes are synthetic. The rules are illustrative and are not a test of regulatory compliance.


## Technical skills demonstrated

| Skill | Working evidence |
| --- | --- |
| Portfolio controls and data modeling | [Point-in-time mandates, look-through and attribution](model.py) |
| SQL validation and reconciliation | [Independent exposure logic](exposure-check.sql), [parity tests](test_model.py) |
| BI dashboard design and accessibility | [Editorial explorer](index.html), [hierarchy and export](book.js) |

## What the model found

The experiment profiles **276,480 position snapshots** across **96 portfolios**, **40 instruments** and **72 synthetic trading sessions**. It models **6,912 account-day reviews**. Counts are account-days, not unique accounts or issuer alerts.

| Outcome | Reviews | Operational decision |
|:--|--:|:--|
| Within limit | 4,470 | Retain evidence and continue monitoring |
| Previously over limit | 1,602 | Track as an existing issue; do not open a duplicate incident automatically |
| Market drift | 33 | Route to passive-drift review |
| Trading-driven breach | 22 | Examine the trade and its authorization |
| Policy change | 17 | Verify the rule revision and notify the owner |
| Insufficient evidence | 768 | Refresh the underlying holdings file, then rerun |

The 72 newly flagged account-days did **not** all imply a trade issue: 50 were classified as price drift or a policy change under these rules. Eight deliberately stale sessions affected all 96 accounts because each held the synthetic pooled vehicle whose composition was stale. This clustered failure mode is a design choice, not an estimated real-world data-outage rate.

### Trace three actual cases

| Case | Session | Evidence |
|:--|:--|:--|
| M-081 · Indigo | 2025-01-15 | 18.353% prior close → 18.778% repriced → 18.778% actual close against an 18.500% cap. Opening quantities alone crossed the cap. |
| M-052 · Dovetail | 2025-01-23 | 17.363% prior close → 17.387% repriced → 18.709% actual close against an 18.500% cap. Trading accounts for approximately 132.1 bp of the exposure change. |
| M-021 · Indigo | 2025-02-10 | Actual close was 18.121%, below the former 18.500% cap but above the revised 16.000% cap. This is a policy-change case. |

## Design decisions

1. **Resolve policy at the cutoff.** A rule must be effective, unexpired, and known on the session date. The latest eligible effective date wins. The R3 window begins March 10 but its revision reaches the desk March 13, so the recorded March 10–12 decisions cannot use it.
2. **Normalize to NAV.** Direct issuer values and pooled contributions share a single denominator equal to cash plus all marked holdings. Each pooled asset is allocated once across underlying issuer families; the pooled vehicle is not counted again as a direct issuer.
3. **Build a no-trade counterfactual.** Reprice opening holdings at the day's closing marks. Actual closing holdings and cash then isolate what trade activity changed. The model assumes no costs, FX, external flows or intraday fills.
4. **Use one transparent account label.** Evaluate the issuer with largest closing cap excess (or least headroom). Staleness blocks first. At or below cap is clear; a prior breach takes priority over new attribution. A stricter cap is classified as a policy change only when closing exposure would still pass the old cap and opening exposure already exceeds the new cap. Otherwise a no-trade crossing is classified as market drift, or an actual-only crossing as trading-driven. Mixed causes are not estimated separately; both cap versions and exposure legs remain available for review.
5. **Separate control evidence from exploratory detail.** The published shelf holds up to three examples of each outcome per day. Totals use every portfolio. Stale sample traces are withheld. Position histories are simulated independently of a review being blocked; prior marks exist even when a previous published decision would have been withheld.

The coverage priorities translate to implementable acceptance criteria: no lookahead rule use, no pooled double count, unchanged NAV for an offsetting trade at the close, and no numeric exposure verdict when evidence is incomplete. A real rollout should add prior-valid-control state, validated time zones, change approvals, multi-source reconciliation, exceptions with owners, and more granular source failure isolation.

## Reproduce

Python 3.10+ and standard library only for the model and unit tests.

```sh
python3 model.py
python3 -m unittest -v
python3 model.py --raw position-snapshots.csv.gz
```

The optional raw file contains one row per date/account/instrument with before and after quantities, prices, opening and closing account cash, selected rule and stale-source flag. Account cash is repeated on its position rows for convenience; do not sum it over instruments. Pooled look-through matrices are available from `weights()` in `model.py`. All generation is seeded. The generated browser bundle contains only the daily totals and compact example evidence; it does not need to load the large source file.

| File | Role |
|:--|:--|
| `model.py`, `evidence-data.js` | Seeded synthetic source generation, point-in-time policy, attribution, compact view data |
| `exposure-check.sql` | Independent SQLite calculation and source-readiness check for a staged account |
| `index.html`, `ink.css`, `book.js` | Responsive editorial evidence explorer, issuer hierarchy and CSV download |
| `test_model.py` | Volume and checksum, policy dates, outcome precedence, pooled accounting, SQLite parity, suppression |
| `browser_smoke.py` | Optional Chromium interaction test on 320, 390, 768 and 1440px viewports |

To reproduce the browser test: `python3 -m pip install playwright`, `python3 -m playwright install chromium`, and `python3 browser_smoke.py`. Set `CHROMIUM_PATH` to use an existing Chromium binary.

**Skills on display:** portfolio controls and investigation routing, data modeling, point-in-time SQL and Python validation, dashboard design, UAT and operational documentation.
