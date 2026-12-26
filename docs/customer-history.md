# Customer history: design draft

Status: planned, not implemented.

## Problem

If a customer moves from Colorado to Texas, historical orders should not be reclassified as Texas sales simply because the current customer record changed. The existing customer dimension holds one record per customer, so it cannot answer this accurately once customer attributes begin changing.

The first idea was to track the last address change. That only handles the latest move. Multiple moves need multiple versions of the same customer.

## Proposed dimension

Use SCD Type 2 with one persistent row per customer version and a unique version key:

| Version key | Customer ID | Region (illustrative) | Valid from | Valid to |
|---:|---:|---|---|---|
| 1001 | 100 | Colorado | 2024-01-01 | 2025-06-01 |
| 1002 | 100 | Texas | 2025-06-01 | 2026-08-01 |
| 1003 | 100 | Florida | 2026-08-01 | NULL |

The actual project tracks `region` and `segment`, rather than state or full address.

Joining only on customer ID creates fanout: each order matches all versions of that customer. DISTINCT on order and region does not fix the problem because those combinations differ. Match the fact to the correct version using the transaction time:

```sql
on f.customer_id = d.customer_id
and f.order_date >= d.valid_from
and (f.order_date < d.valid_to or d.valid_to is null)
```

The intervals are half-open, so a transaction exactly at a change boundary cannot match two versions.

## Snapshot approach

The source has an ingestion timestamp that changes on every reload. It is not a reliable customer-modification time. The proposed dbt snapshot uses the check strategy:

```yaml
strategy: check
unique_key: customer_id
check_cols:
  - region
  - segment
```

This captures a new version when a tracked attribute changes, not merely when the source is reloaded.

A regular view is insufficient to retain history; the snapshot must persist the prior and new versions. Run snapshots after source data has passed relevant quality checks.

## What needs to be proven

- First snapshot creates one version per customer.
- An unchanged reload creates no new version.
- A changed region or segment closes the prior version and creates one active row.
- Multiple changes preserve each observed version; intervals never overlap.
- Fact joins retain the original order count and revenue.
- Orders earlier than the first snapshot are handled explicitly. Snapshot observation times cannot establish a customer's pre-snapshot region. We need a defined policy for unknown history, and a date/timestamp precision decision before using the temporal join in reporting.

This is the next implementation increment. The examples describe the design, not results from an executed snapshot.
