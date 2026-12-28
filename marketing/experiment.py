from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from math import sqrt
from random import Random

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.stats import t


@dataclass(frozen=True)
class Campaign:
    name: str
    contact_cost_cents: int
    extra_order_probability: float


# Assumptions for the simulated pilot, not measured campaign data.
CAMPAIGNS = (
    Campaign("Email", 200, 0.25),
    Campaign("SMS", 500, 0.17),
    Campaign("Paid social", 1200, 0.07),
    Campaign("Paid search", 1600, 0.0),
)


@dataclass(frozen=True)
class Order:
    customer_id: int
    order_date: date
    net_sales_cents: int
    gross_profit_cents: int


def simulate(customers, orders, start, end, seed, campaigns=CAMPAIGNS):
    if not campaigns or len({c.name for c in campaigns}) != len(campaigns):
        raise ValueError("Campaign names must be unique")
    for campaign in campaigns:
        if campaign.contact_cost_cents <= 0 or not 0 <= campaign.extra_order_probability <= 1:
            raise ValueError("Invalid campaign cost or simulation probability")
    if end < start:
        raise ValueError("End precedes start")

    customer_ids = sorted(customers)
    if len(customer_ids) != len(set(customer_ids)) or len(customer_ids) < 4 * len(campaigns):
        raise ValueError("Each arm needs at least two distinct customers")

    # Shuffle once and distribute evenly, so no customer gets two campaigns.
    rng = Random(seed)
    rng.shuffle(customer_ids)
    groups = [(campaign, arm) for campaign in campaigns for arm in ("control", "treatment")]

    days = (end - start).days + 1
    history_start = start - timedelta(days=days)
    previous_orders = []
    customer_totals = defaultdict(lambda: [0, 0, 0])
    for order in orders:
        if history_start <= order.order_date < start:
            previous_orders.append(order)
        elif start <= order.order_date <= end:
            totals = customer_totals[order.customer_id]
            totals[0] += 1
            totals[1] += order.net_sales_cents
            totals[2] += order.gross_profit_cents

    if not previous_orders:
        raise ValueError("No completed orders in the pre-pilot donor period")

    assignments = []
    events = []
    simulated_orders = []
    outcomes = []
    spend = defaultdict(int)

    for i, customer_id in enumerate(customer_ids):
        campaign, arm = groups[i % len(groups)]
        assignments.append({
            "customer_id": customer_id,
            "campaign": campaign.name,
            "arm": arm,
            "assigned_date": start.isoformat(),
        })

        # Customers without purchases still belong in the experiment.
        order_count, sales, profit = customer_totals[customer_id]
        if arm == "treatment":
            events.append({
                "customer_id": customer_id,
                "campaign": campaign.name,
                "event": "contact",
                "event_date": start.isoformat(),
            })
            spend[campaign.name] += campaign.contact_cost_cents

            # Use a historical order value rather than inventing a second pricing model.
            if rng.random() < campaign.extra_order_probability:
                sample = rng.choice(previous_orders)
                order_date = start + timedelta(days=rng.randrange(days))
                simulated_orders.append({
                    "customer_id": customer_id,
                    "campaign": campaign.name,
                    "order_date": order_date.isoformat(),
                    "net_sales_cents": sample.net_sales_cents,
                    "gross_profit_cents": sample.gross_profit_cents,
                })
                order_count += 1
                sales += sample.net_sales_cents
                profit += sample.gross_profit_cents

        outcomes.append({
            "customer_id": customer_id,
            "campaign": campaign.name,
            "arm": arm,
            "completed_orders": order_count,
            "converted": int(order_count > 0),
            "net_sales_cents": sales,
            "gross_profit_cents": profit,
        })

    spend_rows = [
        {"campaign": campaign.name, "spend_date": start.isoformat(),
         "spend_cents": spend[campaign.name]}
        for campaign in campaigns
    ]
    return assignments, events, simulated_orders, spend_rows, outcomes


def holm_adjust(pvalues):
    adjusted = [0.0] * len(pvalues)
    running_max = 0.0
    for rank, index in enumerate(sorted(range(len(pvalues)), key=pvalues.__getitem__)):
        running_max = max(running_max, (len(pvalues) - rank) * pvalues[index])
        adjusted[index] = min(1.0, running_max)
    return adjusted


def welch(control, treatment, alpha=0.05):
    control = np.asarray(control, dtype=float)
    treatment = np.asarray(treatment, dtype=float)
    if min(len(control), len(treatment)) < 2:
        raise ValueError("Welch inference requires at least two customers per arm")

    difference = float(treatment.mean() - control.mean())
    control_var = float(control.var(ddof=1) / len(control))
    treatment_var = float(treatment.var(ddof=1) / len(treatment))
    standard_error = sqrt(control_var + treatment_var)
    if standard_error == 0:
        # There's no usable variance estimate in this sample.
        return difference, 1.0, None, None

    df = (control_var + treatment_var) ** 2 / (
        control_var ** 2 / (len(control) - 1)
        + treatment_var ** 2 / (len(treatment) - 1)
    )
    p_value = float(2 * t.sf(abs(difference / standard_error), df))
    margin = float(t.ppf(1 - alpha / 2, df)) * standard_error
    return difference, p_value, difference - margin, difference + margin


def analyze(outcomes, spend_rows, alpha=0.05):
    groups = defaultdict(list)
    seen = set()
    for row in outcomes:
        if row["customer_id"] in seen:
            raise ValueError("Customer appears in multiple outcome rows")
        if row["arm"] not in ("control", "treatment"):
            raise ValueError("Unknown experiment arm")
        seen.add(row["customer_id"])
        groups[row["campaign"], row["arm"]].append(row)

    campaign_spend = {}
    for row in spend_rows:
        if row["campaign"] in campaign_spend or row["spend_cents"] <= 0:
            raise ValueError("Expected one positive pilot spend per campaign")
        campaign_spend[row["campaign"]] = row["spend_cents"] / 100
    if set(campaign_spend) != {campaign for campaign, _ in groups}:
        raise ValueError("Spend and outcome campaigns differ")

    results = []
    for campaign, spend in campaign_spend.items():
        control = groups[campaign, "control"]
        treatment = groups[campaign, "treatment"]
        n_control = len(control)
        n_treatment = len(treatment)
        if min(n_control, n_treatment) < 2 or abs(n_control - n_treatment) > 1:
            raise ValueError("Missing arm or unexpected sample ratio")

        control_profit = [r["gross_profit_cents"] / 100 for r in control]
        treatment_profit = [r["gross_profit_cents"] / 100 for r in treatment]
        profit_lift, p_value, low, high = welch(control_profit, treatment_profit)
        # Bonferroni bound: more conservative when comparing several campaigns.
        _, _, lower_bound, _ = welch(control_profit, treatment_profit, alpha / len(campaign_spend))

        control_sales = np.mean([r["net_sales_cents"] / 100 for r in control])
        treatment_sales = np.mean([r["net_sales_cents"] / 100 for r in treatment])
        control_cr = np.mean([r["converted"] for r in control])
        treatment_cr = np.mean([r["converted"] for r in treatment])

        incremental_sales = float((treatment_sales - control_sales) * n_treatment)
        incremental_profit = profit_lift * n_treatment
        net_profit = incremental_profit - spend
        cost_per_customer = spend / n_treatment

        results.append({
            "campaign": campaign,
            "control_n": n_control,
            "treatment_n": n_treatment,
            "control_conversion_rate": float(control_cr),
            "treatment_conversion_rate": float(treatment_cr),
            "conversion_lift_pp": float((treatment_cr - control_cr) * 100),
            "relative_conversion_lift": float((treatment_cr - control_cr) / control_cr) if control_cr else None,
            "control_gp_per_customer": float(np.mean(control_profit)),
            "treatment_gp_per_customer": float(np.mean(treatment_profit)),
            "incremental_gp_per_customer": profit_lift,
            "p_value": p_value,
            "ci95_low": low,
            "ci95_high": high,
            "simultaneous_gp_lower_bound": lower_bound,
            "pilot_spend_usd": spend,
            "cost_per_customer_usd": cost_per_customer,
            "estimated_incremental_sales_usd": incremental_sales,
            "estimated_incremental_gp_usd": incremental_profit,
            "estimated_net_incremental_profit_usd": net_profit,
            "incremental_roas": incremental_sales / spend,
            "incremental_profit_roi": net_profit / spend,
        })

    adjusted_pvalues = holm_adjust([row["p_value"] for row in results])
    for row, p_value in zip(results, adjusted_pvalues):
        row["holm_p_value"] = p_value
        lower_bound = row["simultaneous_gp_lower_bound"]
        row["profitable_with_confidence"] = bool(
            p_value < alpha
            and lower_bound is not None
            and lower_bound > row["cost_per_customer_usd"]
        )
    return results


def allocate_budget(results, budget_cents, mode="conservative"):
    if budget_cents < 0 or mode not in ("conservative", "point_estimate"):
        raise ValueError("Invalid budget or optimization mode")

    costs = np.array([round(row["cost_per_customer_usd"] * 100) for row in results], dtype=float)
    if not len(costs) or np.any(costs <= 0):
        raise ValueError("Positive contact costs required")

    caps = []
    net_values = []
    for row in results:
        if mode == "conservative":
            profit = row["simultaneous_gp_lower_bound"]
        else:
            profit = row["incremental_gp_per_customer"]

        net = profit - row["cost_per_customer_usd"] if profit is not None else 0.0
        eligible = net > 0 and (mode == "point_estimate" or row["profitable_with_confidence"])
        caps.append(row["treatment_n"] if eligible else 0)
        net_values.append(net if eligible else 0.0)

    # Use integer contacts; SciPy minimizes, so negate estimated net profit.
    solution = milp(
        c=-np.asarray(net_values),
        integrality=np.ones(len(costs)),
        bounds=Bounds(np.zeros(len(costs)), np.asarray(caps)),
        constraints=LinearConstraint(costs.reshape(1, -1), 0, budget_cents),
        options={"mip_rel_gap": 0},
    )
    if not solution.success or solution.x is None:
        raise RuntimeError(f"Budget allocation failed: {solution.message}")

    contacts = np.rint(solution.x).astype(int)
    if np.any(contacts < 0) or np.any(contacts > caps) or costs @ contacts > budget_cents:
        raise RuntimeError("Optimizer returned infeasible plan")

    allocation = []
    for i, row in enumerate(results):
        point_profit = row["incremental_gp_per_customer"] - row["cost_per_customer_usd"]
        allocation.append({
            "mode": mode,
            "campaign": row["campaign"],
            "eligible": bool(caps[i]),
            "max_contacts": int(caps[i]),
            "allocated_contacts": int(contacts[i]),
            "allocated_spend_usd": float(costs[i] * contacts[i] / 100),
            "projected_net_profit_usd": float(net_values[i] * contacts[i]),
            "projected_point_net_profit_usd": float(point_profit * contacts[i]),
        })
    return allocation
