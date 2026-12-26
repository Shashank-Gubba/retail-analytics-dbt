# Retail Analytics & Data Quality with dbt

A standalone analytics engineering project using **Python, PostgreSQL 16, dbt Core, SQL/Jinja, Docker and GitHub Actions**. A deterministic synthetic retailer simulates 100,000 orders over a 365-day window. The key deliverable is a **blocking data-quality gate** before analytical tables are rebuilt.

## Architecture

```mermaid
flowchart TD
  A[Synthetic retailer CSVs] --> B[Python COPY into PostgreSQL retail_raw]
  B --> C[dbt source freshness]
  C --> D[6 staging views]
  D --> E[2 intermediate reconciliation views]
  E --> F{dbt quality gate}
  F -->|Critical test fails| G[Stop; retain prior mart tables]
  F -->|Gate passes| H[8 dimensional and analytical marts]
  H --> I[Post-mart reconciliation tests]
  I --> J[Power BI / SQL analysis]
  F --> K[Failed-row audit tables and JSON reports]
```

## Quickstart (Docker)

Install Docker Desktop or Docker Engine with the Compose plugin. Run these commands from the repository root.

```bash
docker compose up -d postgres
docker compose run --rm pipeline python scripts/pipeline.py --orders 100000 --report-dir reports/run-clean --docs
```

This builds the Python/dbt image, generates and loads CSVs, checks freshness, builds and tests staging/intermediate views, builds marts only if the critical gate passes, runs mart checks, and generates dbt documentation. **Use a new report directory on each run.**

Demo a deliberately corrupted batch:

```bash
docker compose run --rm pipeline python scripts/pipeline.py --orders 100000 --dirty --report-dir reports/run-dirty
# Expected: nonzero exit code. Critical defects stop the marts phase.
docker compose run --rm pipeline python scripts/verify_demo.py reports/run-dirty/summary.json
```

Restore clean raw data and refresh the marts after the demo:

```bash
docker compose run --rm pipeline python scripts/pipeline.py --orders 100000 --report-dir reports/run-restored --docs
```

View the dbt-generated lineage graph after a successful run with docs:

```bash
docker compose run --rm -p 127.0.0.1:8080:8080 pipeline dbt docs serve --profiles-dir . --host 0.0.0.0 --port 8080
```

Open http://localhost:8080. Stop with Ctrl+C. Shut down with `docker compose down`; add `-v` only if you want to delete the demo database.

### Without Docker

Start PostgreSQL 16 locally and create an empty database with a user permitted to create schemas. Python 3.12 is recommended.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env to match the local database. Export its variables:
set -a
source .env
set +a
python scripts/pipeline.py --orders 100000 --report-dir reports/run-local --docs
```

The profile reads environment variables. The fallback username/password are **local demo credentials only**. PostgreSQL from Compose listens on loopback by default. Do not deploy this configuration to a public network.

## Data model

All amounts are integer USD cents in raw and staging tables; the reporting layers convert to decimal dollars.

| Raw source | Grain |
|---|---|
| customers | One customer |
| products | One product |
| orders | One order, including pending/cancelled orders |
| order_items | One order line |
| payments | One payment status per order (simulation constraint) |
| returns | One return event for an order line |

| Reporting table (schema `analytics_marts` by default) | Grain / use |
|---|---|
| dim_customers | Customer dimension |
| dim_products | Catalog dimension |
| fct_orders | Completed orders; AOV and order count |
| fct_sales | Completed order lines; product revenue and profitability |
| mart_daily_sales | Date × region × channel; sales and return rates |
| mart_product_performance | Product-level sales and profitability |
| mart_customer_value | Observed customer value and repeat purchase |
| mart_monthly_sales | Monthly net sales and month-over-month growth |

Staging schema: `analytics_staging`; intermediate: `analytics_intermediate`. The dbt target schema is configurable with `DB_SCHEMA` and dbt appends the layer suffix. Raw schema is fixed at `retail_raw`.

## Test design

| Quality dimension | Test |
|---|---|
| Completeness | Required fields not null; nonempty orders |
| Uniqueness | IDs unique; one payment per order; mart grain |
| Referential integrity | Customer, product, order, return and fact references |
| Validity | Accepted statuses, channels, payment methods; nonnegative prices and amounts |
| Timeliness | dbt source freshness: warns after 12 hours, errors after 24 hours (ingestion time) |
| Reconciliation | Order header = line totals; captured payment = completed order total; returned units ≤ sold units; refund matches quantity |
| Business rules | Valid return and order dates; discounts cannot exceed price |
| Volume anomaly | Warning for daily volume above 3× observed median and above 50 orders |
| Reporting consistency | Facts and aggregate marts reconcile to source sales less refunds; fact arithmetic |

The corrupt-batch fixture injects a duplicate order, missing region, orphan customer, invalid status, negative catalog price, payment mismatch, excessive return quantity and incorrect refund. The same tests run on both clean and dirty data.

`dbt test --select tag:gate` runs the pre-mart tests. Error-severity failures block publishing; the daily volume anomaly is intentionally a warning, not a hard failure. `dbt test --select tag:mart_checks` validates reporting tables after their build. Typed PostgreSQL ingestion rejects malformed types or mismatched CSV headers before dbt can run.

## Auditability

- Per-run `reports/run-*/summary.json`: deterministic counts, phase exit codes, outcomes and failed test IDs.
- Per-phase dbt logs and JSON artifacts (run results, source freshness, manifests, docs catalog).
- dbt stores rows from failed tests in the target schema's generated audit schema(s), e.g. `analytics_dbt_test__audit`. Inspect the actual relation names in the test run results/logs. These tables are replaced as tests rerun; use saved artifacts for historical run outcomes.
- GitHub Actions executes a clean build and verifies that a corrupt batch fails specifically at the quality gate. The workflow uploads its reports.

## Example analysis (SQL)

```sql
select sum(net_sales_usd) as net_revenue,
       sum(gross_profit_usd) as gross_profit,
       count(*) as completed_orders,
       round(avg(net_sales_usd), 2) as average_order_value,
       round(100.0 * sum(returned_quantity) / nullif(sum(quantity), 0), 2) as return_rate_pct
from analytics_marts.fct_orders;

select sales_month, net_sales_usd, month_over_month_growth_pct
from analytics_marts.mart_monthly_sales
order by sales_month;

select product_name, category, net_sales_usd, gross_profit_usd, unit_return_rate_pct
from analytics_marts.mart_product_performance
order by net_sales_usd desc
limit 10;
```

See [reports/verified_kpis.json](reports/verified_kpis.json) and [reports/validation.md](reports/validation.md) for the actual local validation results.

## Metric assumptions and boundaries

- **Net sales** = gross sales − discounts − refunds; only completed orders count.
- **Gross profit** = net sales − net COGS. Returned units are assumed restockable, so their cost is reversed. No shipping, taxes, overhead or payment fees are simulated; gross profit is not net income.
- Refunds are attributed to the **original sale date**, not the refund cash-flow date.
- Average order value = total net sales / completed orders. Do not average daily AOVs across groups; use weighted totals. Distinct purchasing customers are not additive across groups.
- Customer value is **observed within the generated window**, not a predictive CLV model; repeat customers have more than one completed order.
- Month-over-month growth uses adjacent observed months. The first and last calendar months may be partial because the data covers 365 rolling days.
- Freshness checks ingestion time rather than source event time. The anomaly check catches extreme high-volume days; it does not detect every type of anomaly.
- This is a local portfolio project using full snapshot ingestion and full mart rebuilds, not a streaming ingestion or production deployment. The critical gate protects the prior physical mart tables from a dirty raw batch; the raw/staging relations still reflect the bad batch. Post-mart failure or concurrent executions are not an atomic promotion/rollback mechanism.

## Next phase

Incremental ingestion with watermark and late-arriving return handling, customer SCD Type 2 snapshots, runtime data contracts, atomic promotion of validated marts, and a Power BI dashboard connected to the analytics schema.
