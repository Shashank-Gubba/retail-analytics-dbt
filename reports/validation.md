# Pipeline validation

## Full-size local test (December 19, 2026)

PostgreSQL 16.2, dbt Core 1.11.17, dbt-postgres 1.10.2; seed 42; 100,000 simulated orders through December 19, 2026.

| Phase | Clean run | Dirty run |
|---|---:|---:|
| Source freshness | 6 passed | 6 passed |
| Staging/intermediate models | 8 built | 8 built |
| Pre-mart tests | 75 passed | 66 passed, 9 failed |
| Reporting tables | 8 built | Not rebuilt |
| Mart tests | 34 passed | Not run |
| Result | Passed | Blocked |

The clean load contained 474,611 records across the six source tables. The dirty load detected all eight injected errors and an additional order-total reconciliation failure. Its exit code was 1.

| Failed check | Failure rows |
|---|---:|
| Invalid order status | 1 |
| Negative product price | 1 |
| Missing customer region | 1 |
| Incorrect refund amount | 1 |
| Payment reconciliation | 2 |
| Orphan customer | 1 |
| Order-total reconciliation | 2 |
| Excess return quantity | 1 |
| Duplicate order ID | 1 |

Failure rows can overlap across related tests.

## Retail KPI check

| Metric | Clean result |
|---|---:|
| Completed orders | 92,099 |
| Net sales | $89,605,980.74 |
| Gross profit | $41,299,099.28 |
| Units sold | 577,533 |
| Units returned | 23,995 |

These order-level totals remained the same after the rejected batch.

## Smaller repeat test and GitHub Actions

A separate local run with 3,000 orders repeated the clean/dirty test. All eight mart row counts and content fingerprints matched before and after the bad batch.

The [GitHub Actions run](https://github.com/Shashank-Gubba/retail-analytics-dbt/actions/runs/51892170560) for commit `88353fe` completed successfully on December 25, 2026. It runs the same 3,000-order checks.

Local outputs: [clean summary](clean_summary.json), [dirty summary](dirty_summary.json), [KPIs](verified_kpis.json), [clean fingerprint](ci_clean_mart_snapshot.json) and [dirty fingerprint](ci_dirty_mart_snapshot.json).
