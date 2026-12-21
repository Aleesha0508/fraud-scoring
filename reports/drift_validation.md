# Fraud Scoring — Synthetic Drift Validation

- Generated: 2026-12-21T11:00:28.988272+00:00
- Feature tested: `amount`
- Reference: Day 2 training split (steps 1–301)
- Model retrained: **No**
- Model threshold: `0.94921416`

## Test results

| Test | PSI | Status | Samples | Result |
|---|---:|---|---:|---|
| Stable distribution | 0.00000000 | stable | 10,000 | PASS |
| Deliberately shifted distribution | 8.28102448 | drift | 10,000 | PASS |
| Hand-calculated PSI | 0.04054651 | calculation verified | 2 | PASS |
| Empty-bin handling | 4.60424924 | finite | 1 | PASS |

## Details

### Stable distribution

Synthetic observations reproduce the reference bin proportions.

### Deliberately shifted distribution

All synthetic observations are placed above the reference amount range.

### Hand-calculated PSI

Function output matches the mathematical PSI formula.

### Empty-bin handling

Zero-frequency bins are safely handled using epsilon clipping.

## Interpretation

- PSI below 0.10: stable.
- PSI from 0.10 to below 0.25: watch.
- PSI of 0.25 or higher: drift.

The shifted sample is deliberately synthetic. It validates the PSI detection mechanism; it does not demonstrate drift in real production traffic.

The live drift checker still requires at least 500 valid recent decisions before interpreting PSI.
