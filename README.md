# Retail Analytics with dbt

I started this project to practice dbt on a separate retail dataset, with data quality as a first-class part of the pipeline. The question I wanted to answer was simple: how do we keep bad transactions from showing up in a sales dashboard?

The first version uses a full refresh and deliberately corrupts a copy of the input data to test whether the warehouse catches the errors.

## How it works

```mermaid
flowchart LR
    A[Retail CSVs] --> B[PostgreSQL raw]
    B --> C[dbt staging and intermediate]
    C --> D{Quality tests}
    D -->|Pass| E[Reporting marts]
    D -->|Fail| F[Stop and log failures]
    E --> G[Mart tests]
```

**Stack:** Python, PostgreSQL, dbt Core, SQL/Jinja, Docker and GitHub Actions.

The generator produces customers, products, orders, order lines, payments and returns. dbt builds two dimensions, two fact tables and four reporting marts for revenue, gross profit, product performance and customer behavior.

## Run it

With Docker and Compose installed, run from the repository root:

```bash
docker compose up -d postgres
docker compose run --rm pipeline python scripts/pipeline.py --orders 100000 --report-dir reports/run-clean --docs
```

Then load intentionally bad records:

```bash
docker compose run --rm pipeline python scripts/pipeline.py --orders 100000 --dirty --report-dir reports/run-dirty
docker compose run --rm pipeline python scripts/verify_demo.py reports/run-dirty/summary.json
```

The dirty run should exit with a nonzero status at the quality gate. Use a new report directory each time. See [setup instructions](docs/setup.md) to restore clean data, run without Docker or view dbt lineage.

## Results

| Test | Clean data | Corrupted data |
|---|---:|---:|
| Pre-mart checks passed | 75/75 | 66/75 |
| Post-mart checks passed | 34/34 | Not run |
| Marts rebuilt | Yes | No |

The local test used 100,000 orders and 474,611 source records. Eight injected defects caused nine test failures. In a separate 3,000-order run, the content fingerprints of all eight marts matched before and after the bad batch.

GitHub Actions ran the clean/dirty checks successfully on [the initial project commit](https://github.com/Shashank-Gubba/retail-analytics-dbt/actions/runs/51892170560).

See the [validation results](reports/validation.md) for the breakdown.

## Example query

```sql
select
    sum(net_sales_usd) as net_revenue,
    count(*) as completed_orders,
    round(avg(net_sales_usd), 2) as average_order_value
from analytics_marts.fct_orders;
```

## Marketing experiments

The [marketing module](marketing/README.md) uses the V1 sales data to simulate A/B tests for four campaigns and allocate a limited budget based on incremental profit. Marketing data is simulated; none of the existing sales tables are changed.

## Where I'm taking this

- Track changes to customer region and loyalty segment with SCD Type 2.
- Process incremental sales and late-arriving returns.
- Separate noncritical rejected records from critical financial failures.
- Connect a Power BI dashboard.

The current pipeline stops before it rebuilds marts when a critical pre-mart test fails. It doesn't yet have a transactional publish/rollback step for failures after marts are built.

[Data model and assumptions](docs/data-model.md) · [Quality gate and audit logs](docs/quality-gate.md) · [Customer history design notes](docs/customer-history.md)

## AI use

ChatGPT assisted with the implementation, testing and documentation of V1 and the marketing module. I chose the project goals and am working through the modeling decisions.
