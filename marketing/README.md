# Marketing A/B tests

The original dataset has sales and returns but no campaign history. I wanted to see which campaigns would be worth funding if the retailer had a limited marketing budget.

This module simulates a campaign pilot using the existing transactions. The campaign responses and costs are assumed, so none of the results represent actual marketing performance.

## Setup

Run from the repository root:

```bash
pip install -r marketing/requirements.txt
python marketing/run.py --budget 6000 --output reports/run-marketing
python -m unittest discover -s marketing -v
```

The default run uses the same V1 generator, seed 42 and snapshot date (2026-12-19). It saves the assignments, contact events, spend, customer outcomes and results as CSVs without modifying V1.

To use the published PostgreSQL marts instead, run V1 with clean data, install `requirements.txt`, set the DB environment variables and use:

```bash
python marketing/run.py --source warehouse --as-of 2026-12-19 --budget 6000 --output reports/run-marketing-db
```

Use the date of your clean snapshot and a new output directory each time.

## Experiment

The pilot splits 10,000 customers into four groups of 2,500, with 1,250 control and 1,250 treatment customers per campaign. Each customer can belong to only one campaign. Customers who place no orders still count towards that group's results.

The pilot runs from October 23 to November 19, 2026, leaving 30 days before the snapshot to account for returns. Extra simulated purchases use order values from the preceding 28 days rather than a separate price distribution.

| Campaign | Cost per contact | Assumed chance of an extra order |
|---|---:|---:|
| Email | $2 | 25% |
| SMS | $5 | 17% |
| Paid social | $12 | 7% |
| Paid search | $16 | 0% |

Gross profit per assigned customer is the primary metric. Conversion is useful for comparison, but it doesn't account for the cost of acquiring an order. The model uses Welch's t-test, with Holm-adjusted p-values for the four comparisons. Net incremental profit is the difference in average gross profit between groups, multiplied by the treatment size, minus campaign spend.

## Results

| Campaign | Conversion lift | Adjusted p-value | Pilot spend | Incremental net profit |
|---|---:|---:|---:|---:|
| Email | +11.12 pp | <0.001 | $2,500 | $156,579 |
| SMS | +8.16 pp | 0.000227 | $6,250 | $86,312 |
| Paid social | +5.28 pp | 0.635 | $15,000 | -$3,854 |
| Paid search | -1.36 pp | 0.494 | $20,000 | -$45,190 |

Paid social looks good if you only look at conversion. Once campaign spend is deducted, the estimated incremental profit is negative. Email and SMS are the only campaigns with a simultaneous lower confidence bound on gross profit per contact above the contact cost.

The pilot spends $43,750. The $6,000 budget is for the next round, not the original pilot. The integer optimizer allocates $2,500 to email and $3,500 to SMS, using the conservative profit estimates. It does not allocate more contacts than were tested. With a $12,000 budget it spends only $8,750 and leaves the rest unused.

Full results: [campaign metrics](examples/campaign_results.csv) and [budget allocation](examples/budget_allocation.csv).

## What I'd improve next

- Use real campaign assignments and spend instead of simulated responses.
- Model diminishing returns at higher spend. The current optimizer assumes a fixed response and contact cost.
- Plan sample sizes before running the experiments.

The ROI in this simulation is unusually high because the original synthetic orders have high values and the response assumptions favor email and SMS. I would not use these numbers to forecast real revenue.

All nine tests pass on the V1 replay. The read-only warehouse path still needs an integration test; there are no additional dbt marketing models or Power BI dashboard yet.

[AI-use note](../README.md#ai-use)
