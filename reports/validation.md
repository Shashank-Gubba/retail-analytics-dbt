# Verified dbt quality-gate demonstration

Executed locally on **2026-12-19** with PostgreSQL 16.2, dbt Core 1.11.17 and dbt-postgres 1.10.2. Seed 42, 100,000 clean orders, through 2026-12-19. These are simulated retail records, not a real company's performance.

## Clean run

| Phase | Result |
|---|---:|
| Raw records loaded across six tables | 474,611 |
| dbt source freshness | 6 passed |
| Staging/intermediate models | 8 built |
| Pre-mart data tests | 75 passed |
| Reporting models (tables) | 8 built |
| Post-mart tests | 34 passed |
| Total dbt data tests | 109 passed |

## Deliberately corrupted run

75 quality-gate tests executed: 66 passed, **9 failed**. The pipeline returned exit code 1 and never rebuilt the marts. All eight explicitly injected defects were detected. The duplicate order also generated a secondary order-total reconciliation failure.

| Failure | Failed result rows |
|---|---:|
| Invalid order status | 1 |
| Negative product price | 1 |
| Null customer region | 1 |
| Incorrect refund amount | 1 |
| Payment reconciliation | 2 |
| Orphan order customer | 1 |
| Order-total reconciliation | 2 |
| Excess return quantity | 1 |
| Duplicate order ID | 1 |

See `clean_summary.json`, `dirty_summary.json`, `verified_kpis.json` and the quality-gate logs. Failure row counts are not necessarily unique corrupted records because defects can propagate across related models.

## Sample retail KPIs

- Completed orders: **92,099**
- Net sales: **$89,605,980.74**
- Gross profit: **$41,299,099.28**
- Units sold: **577,533**
- Units returned: **23,995**

The completed-order aggregate (record count, revenue, gross profit, units sold and units returned) was identical before and after the dirty run.

## CI-equivalent smoke test

The same clean/dirty sequence used by the workflow also ran locally with 3,000 orders. The clean run passed all 109 tests; the dirty run encountered 9 critical failures and blocked. All **eight reporting tables** had identical row counts and content fingerprints before and after that dirty run. Evidence: `ci_clean_mart_snapshot.json`, `ci_dirty_mart_snapshot.json`, `ci_clean_summary.json` and `ci_dirty_summary.json`. This verifies the workflow's commands locally; the GitHub-hosted workflow itself has not run.
