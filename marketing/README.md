# Marketing experiments and budget allocation

The retail mart does not contain campaign exposure, assignment or cost data. This is a **simulation**, not a historical attribution study. It exercises the full decision process on the same V1 transactions and does not change any V1 rows or reporting tables. ChatGPT assisted with this implementation.

## Run

From the repository root, install the separate statistics dependencies:

```bash
python -m pip install -r marketing/requirements.txt
python -m unittest discover -s marketing -v
python marketing/run.py --budget 6000 --output reports/run-marketing
```

The default replay regenerates the published V1 sample (100,000 orders, seed 42, as of 2026-12-19) using the existing generator; its completed-order totals are checked by a regression test. Use a new report directory on each run.

Alternatively, after a **successful clean** V1 pipeline run, install the existing repository requirements as well and use PostgreSQL marts read-only:

```bash
python -m pip install -r requirements.txt
python marketing/run.py --source warehouse --as-of 2026-12-19 --budget 6000 --output reports/run-marketing-db
```

Set the DB environment variables as described in the V1 setup instructions and supply the actual clean snapshot date; the code requires completed-order coverage through that date. This mode reads `analytics_marts.dim_customers` and `analytics_marts.fct_orders` (the prefix follows `DB_SCHEMA`). Warehouse mode has not been integration-tested in the development environment; the offline replay has been.

## Experimental design

- One randomized customer per row. Four mutually exclusive two-arm experiments; 1,250 treatment and 1,250 control customers per channel in the full replay. Customers with zero orders stay in the denominator.
- Assign to treatment/control independently of historical pilot outcomes, then retrospectively simulate contact and incremental purchasing. Each simulated treatment customer has one contact; controls receive none.
- Use a 28-day outcome window (2026-10-23 through 2026-11-19 inclusive). Leave 30 days for returns to mature at the snapshot date. Additional treatment purchases independently occur with the artificial probabilities below, sampling the net sales and gross profit of completed orders from the *preceding* 28 days. This keeps the order value distribution tied to V1. Historical purchases remain unchanged; experimental purchases exist only in the simulation.

| Channel | Assumed contact cost | Assumed probability of one extra purchase |
|---|---:|---:|
| Email | $2 | 25% |
| SMS | $5 | 17% |
| Paid social | $12 | 7% |
| Paid search | $16 | 0% |

These are illustrative model inputs, not industry benchmarks. The pilot's $43,750 simulated spend is distinct from the configurable **future** allocation budget. The synthetic transaction generator has unusually high order values, and these chosen response probabilities create unusually large estimated ROI. Neither should be used as a real-world forecast.

## Analysis and allocation

The primary metric is gross profit per assigned customer, net of returns and cost of goods but before advertising costs. Estimate the intent-to-treat effect as the treatment mean minus the control mean, using the Welch two-sample t-test and 95% intervals. Holm-adjust p-values across the four primary comparisons. Conversion rate lift is descriptive; it is not a second significance gate.

- Estimated incremental sales = (mean treatment sales − mean control sales) × treatment size.
- Estimated incremental gross profit = (mean treatment gross profit − mean control gross profit) × treatment size.
- Net incremental profit = incremental gross profit − campaign spend.
- Incremental ROAS = incremental sales / campaign spend.
- Incremental profit ROI = net incremental profit / campaign spend.
- Budget decision: maximize projected incremental net profit with integer contacts, total spend at or under budget, and no more contacts per channel than its tested treatment count. The conservative policy requires a positive adjusted effect and a Bonferroni simultaneous lower confidence bound exceeding cost per contact. It maximizes lower-bound net profit; a point-estimate scenario is also reported. Neither policy forces spending the entire budget.

This linear allocation assumes comparable future customers, fixed contact costs, and constant marginal response up to the tested volume cap. It does not estimate saturation, channel interactions, additional reach or customer fatigue. Confidence bounds refer to the pilot effect, not guaranteed future returns.

## Default replay results

| Campaign | Control conversion | Treatment conversion | Incremental GP / customer | Holm p | Pilot spend | Net incremental profit | Profit ROI |
|---|---:|---:|---:|---:|---:|---:|---:|
| Email | 50.72% | 61.84% | $127.26 | 1.53e-9 | $2,500 | $156,578.79 | 6,263.15% |
| SMS | 50.48% | 58.64% | $74.05 | 0.000227 | $6,250 | $86,311.68 | 1,380.99% |
| Paid social | 49.92% | 55.20% | $8.92 | 0.635 | $15,000 | −$3,854.29 | −25.70% |
| Paid search | 48.88% | 47.52% | −$20.15 | 0.494 | $20,000 | −$45,189.98 | −225.95% |

For the illustrative $6,000 next budget, both policies allocate $2,500 to Email (1,250 contacts) and $3,500 to SMS (700 contacts). The modeled point net profit is $204,913; the simultaneous lower-bound scenario is $108,980. If the budget is increased to $12,000, the optimizer stops at the $8,750 combined tested-volume cap and leaves $3,250 unspent. These are simulation outputs, **not** real business savings.

## Outputs

The report directory contains:
- `campaigns.csv`, `experiment_assignments.csv`, `campaign_events.csv`, `campaign_spend.csv`, `simulated_orders.csv`
- `customer_outcomes.csv` (one record per assigned customer)
- `campaign_results.csv` (lift, effect, intervals, adjusted p-values, incremental ROI)
- `budget_allocation.csv` and `summary.json` (both policies)

The results can be imported into Power BI. There are no new dbt marketing models or dashboard yet. To use this with actual marketing data, replace the simulator with real experiment assignment, spend and observed post-assignment outcomes, define an outcome window and sample size before launch, and validate exposure and measurement before analysis.

## Validation

Nine unit/regression tests cover randomization, controls, zero-order customers, time windows, economic metrics, Holm correction, integer budget constraints and the original V1 published totals. The full replay and two budget runs were executed with Python 3.12, NumPy 2.3.5 and SciPy 1.17.0.
