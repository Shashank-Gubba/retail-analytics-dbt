# Data quality gate

## Why test before publishing marts?

The pipeline first replaces the raw snapshot, then creates staging and intermediate views. The mart tables are built only after the critical tests pass. Since the marts are materialized tables, a rejected raw batch leaves the previous reporting tables in place.

A failure during post-mart tests is different: new marts may already exist. There is no atomic promotion or automatic rollback in V1. The pipeline reports the failure and exits with a nonzero status.

## Checks

| Type | What is checked |
|---|---|
| Completeness | Required fields and nonempty orders |
| Uniqueness | IDs, one payment per order, reporting grain |
| Relationships | Customer, product, order, return and fact references |
| Valid values | Order status, channel and payment method; valid prices and amounts |
| Freshness | Ingestion timestamp: warning after 12 hours, error after 24 hours |
| Financial reconciliation | Order header against line totals; captured payment against order total; refund amount against returned quantity |
| Business rules | Return quantity, order/return dates, discounts |
| Volume | Daily count greater than 3 times the observed median and greater than 50 |
| Reporting | Fact arithmetic and reconciliation of facts and aggregate marts to source sales less refunds |

The volume test is a warning because an unusually busy day can represent valid demand rather than bad data. It is a simple high-volume threshold, not a general anomaly detector. Freshness uses ingestion time, not event time.

The dirty generator injects a duplicate order, missing region, orphan customer, invalid status, negative price, payment discrepancy, excess return quantity and incorrect refund amount. This exercises both key and financial integrity. Typed PostgreSQL ingestion also rejects malformed types or mismatched CSV headers.

```bash
dbt test --profiles-dir . --select tag:gate
dbt test --profiles-dir . --select tag:mart_checks
```

## Inspect failures

Each pipeline run saves a summary, execution logs and dbt JSON artifacts under its report directory. Failed rows are stored in the dbt audit schema (for example, `analytics_dbt_test__audit`); use the relation names in the logs to inspect them. Audit tables are replaced when tests rerun, so keep the per-run artifacts for history.

GitHub Actions runs both clean and corrupted batches and compares the reporting-table fingerprints. See [validation](../reports/validation.md).

## Remaining work

Full-refresh ingestion is suitable for the current reproducible demo, but expensive for frequent large loads. Incremental processing and handling late data are next steps. A future quarantine mechanism should isolate eligible bad rows without silently publishing incomplete financial totals.
