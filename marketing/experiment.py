"""Customer-randomized campaign pilot and budget allocation.

All campaign assignments, contacts and incremental orders are simulated.
Retail transactions are supplied separately and are never updated.
"""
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


CAMPAIGNS = (
    Campaign("Email", 200, .25),
    Campaign("SMS", 500, .17),
    Campaign("Paid social", 1200, .07),
    Campaign("Paid search", 1600, 0.0),
)


@dataclass(frozen=True)
class Order:
    customer_id: int
    order_date: date
    net_sales_cents: int
    gross_profit_cents: int


def simulate(customers, orders, start, end, seed, campaigns=CAMPAIGNS):
    """Randomize before examining pilot-period outcomes; sample extra orders from pre-period."""
    if not campaigns or len({c.name for c in campaigns}) != len(campaigns):
        raise ValueError("Campaign names must be unique")
    if any(c.contact_cost_cents <= 0 or not 0 <= c.extra_order_probability <= 1 for c in campaigns):
        raise ValueError("Invalid campaign cost or simulation probability")
    if end < start:
        raise ValueError("End precedes start")
    ids = sorted(customers)
    if len(ids) != len(set(ids)) or len(ids) < 4 * len(campaigns):
        raise ValueError("Each arm needs at least two distinct customers")
    rng = Random(seed)
    rng.shuffle(ids)
    cells = [(c, arm) for c in campaigns for arm in ("control", "treatment")]
    days = (end - start).days + 1
    donor_start = start - timedelta(days=days)
    donors = [o for o in orders if donor_start <= o.order_date < start]
    if not donors:
        raise ValueError("No completed orders in the pre-pilot donor period")
    base = defaultdict(lambda: [0, 0, 0])
    for o in orders:
        if start <= o.order_date <= end:
            values = base[o.customer_id]
            values[0] += 1
            values[1] += o.net_sales_cents
            values[2] += o.gross_profit_cents

    assignments, events, simulated_orders, outcomes = [], [], [], []
    spend = defaultdict(int)
    for i, cid in enumerate(ids):
        campaign, arm = cells[i % len(cells)]
        assignments.append(dict(customer_id=cid, campaign=campaign.name, arm=arm,
                                assigned_date=start.isoformat()))
        orders_count, sales, profit = base[cid]
        if arm == "treatment":
            events.append(dict(customer_id=cid, campaign=campaign.name, event="contact",
                               event_date=start.isoformat()))
            spend[campaign.name] += campaign.contact_cost_cents
            if rng.random() < campaign.extra_order_probability:
                sample = rng.choice(donors)
                simulated_orders.append(dict(customer_id=cid, campaign=campaign.name,
                                             order_date=(start + timedelta(days=rng.randrange(days))).isoformat(),
                                             net_sales_cents=sample.net_sales_cents,
                                             gross_profit_cents=sample.gross_profit_cents))
                orders_count += 1
                sales += sample.net_sales_cents
                profit += sample.gross_profit_cents
        outcomes.append(dict(customer_id=cid, campaign=campaign.name, arm=arm,
                             completed_orders=orders_count, converted=int(orders_count > 0),
                             net_sales_cents=sales, gross_profit_cents=profit))
    spend_rows = [dict(campaign=c.name, spend_date=start.isoformat(), spend_cents=spend[c.name])
                  for c in campaigns]
    return assignments, events, simulated_orders, spend_rows, outcomes


def holm_adjust(pvalues):
    """Step-down Holm adjustment controlling family-wise error across campaigns."""
    output = [0.0] * len(pvalues)
    running_max = 0.0
    for rank, index in enumerate(sorted(range(len(pvalues)), key=pvalues.__getitem__)):
        running_max = max(running_max, (len(pvalues) - rank) * pvalues[index])
        output[index] = min(1.0, running_max)
    return output


def welch(control, treatment, alpha=.05):
    """Difference in means, two-sided Welch p-value and confidence interval."""
    a, b = np.asarray(control, dtype=float), np.asarray(treatment, dtype=float)
    if min(len(a), len(b)) < 2:
        raise ValueError("Welch inference requires at least two customers per arm")
    diff = float(b.mean() - a.mean())
    va, vb = float(a.var(ddof=1) / len(a)), float(b.var(ddof=1) / len(b))
    se = sqrt(va + vb)
    if se == 0:
        # A degenerate sample does not provide a usable variance estimate.
        return diff, 1.0, None, None
    df = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    p = float(2 * t.sf(abs(diff / se), df))
    margin = float(t.ppf(1 - alpha / 2, df)) * se
    return diff, p, diff - margin, diff + margin


def analyze(outcomes, spend_rows, alpha=.05):
    """Intent-to-treat analysis: denominator is every randomized customer."""
    groups = defaultdict(list)
    seen = set()
    for row in outcomes:
        if row["customer_id"] in seen:
            raise ValueError("Customer appears in multiple outcome rows")
        if row["arm"] not in ("control", "treatment"):
            raise ValueError("Unknown experiment arm")
        seen.add(row["customer_id"])
        groups[row["campaign"], row["arm"]].append(row)
    spent = {}
    for row in spend_rows:
        if row["campaign"] in spent or row["spend_cents"] <= 0:
            raise ValueError("Expected one positive pilot spend per campaign")
        spent[row["campaign"]] = row["spend_cents"] / 100
    if set(spent) != {campaign for campaign, _ in groups}:
        raise ValueError("Spend and outcome campaigns differ")
    result = []
    for campaign, spend in spent.items():
        a, b = groups[campaign, "control"], groups[campaign, "treatment"]
        if min(len(a), len(b)) < 2 or abs(len(a) - len(b)) > 1:
            raise ValueError("Missing arm or unexpected sample ratio")
        ap = [r["gross_profit_cents"] / 100 for r in a]
        bp = [r["gross_profit_cents"] / 100 for r in b]
        gp, p, low, high = welch(ap, bp)
        # Simultaneous family-wise 95% bounds for conservative decisions.
        _, _, conservative_low, _ = welch(ap, bp, alpha / len(spent))
        a_sales = np.mean([r["net_sales_cents"] / 100 for r in a])
        b_sales = np.mean([r["net_sales_cents"] / 100 for r in b])
        a_cr = np.mean([r["converted"] for r in a])
        b_cr = np.mean([r["converted"] for r in b])
        inc_sales = float((b_sales - a_sales) * len(b))
        inc_gp = gp * len(b)
        cost_per_customer = spend / len(b)
        result.append(dict(
            campaign=campaign, control_n=len(a), treatment_n=len(b),
            control_conversion_rate=float(a_cr), treatment_conversion_rate=float(b_cr),
            conversion_lift_pp=float((b_cr - a_cr) * 100),
            relative_conversion_lift=float((b_cr - a_cr) / a_cr) if a_cr else None,
            control_gp_per_customer=float(np.mean(ap)), treatment_gp_per_customer=float(np.mean(bp)),
            incremental_gp_per_customer=gp, p_value=p, ci95_low=low, ci95_high=high,
            simultaneous_gp_lower_bound=conservative_low,
            pilot_spend_usd=spend, cost_per_customer_usd=cost_per_customer,
            estimated_incremental_sales_usd=inc_sales, estimated_incremental_gp_usd=inc_gp,
            estimated_net_incremental_profit_usd=inc_gp - spend,
            incremental_roas=inc_sales / spend, incremental_profit_roi=(inc_gp - spend) / spend,
        ))
    for row, p_adj in zip(result, holm_adjust([r["p_value"] for r in result])):
        row["holm_p_value"] = p_adj
        row["profitable_with_confidence"] = bool(
            p_adj < alpha and row["simultaneous_gp_lower_bound"] is not None
            and row["simultaneous_gp_lower_bound"] > row["cost_per_customer_usd"])
    return result


def allocate_budget(results, budget_cents, mode="conservative"):
    """Integer linear optimization over contacts, with tested-volume caps.

    Conservative policy maximizes simultaneous lower-bound net profit.
    Point-estimate policy is a sensitivity scenario, not a deployment recommendation.
    """
    if budget_cents < 0 or mode not in ("conservative", "point_estimate"):
        raise ValueError("Invalid budget or optimization mode")
    costs = np.array([round(r["cost_per_customer_usd"] * 100) for r in results], dtype=float)
    if not len(costs) or np.any(costs <= 0):
        raise ValueError("Positive contact costs required")
    caps = []
    net_values = []
    for row in results:
        gp = (row["simultaneous_gp_lower_bound"] if mode == "conservative"
              else row["incremental_gp_per_customer"])
        net = gp - row["cost_per_customer_usd"] if gp is not None else 0.0
        eligible = net > 0 and (mode == "point_estimate" or row["profitable_with_confidence"])
        caps.append(row["treatment_n"] if eligible else 0)
        net_values.append(net if eligible else 0.0)
    solve = milp(c=-np.asarray(net_values), integrality=np.ones(len(costs)),
                 bounds=Bounds(np.zeros(len(costs)), np.asarray(caps)),
                 constraints=LinearConstraint(costs.reshape(1, -1), 0, budget_cents),
                 options={"mip_rel_gap": 0})
    if not solve.success or solve.x is None:
        raise RuntimeError(f"Budget allocation failed: {solve.message}")
    contacts = np.rint(solve.x).astype(int)
    if np.any(contacts < 0) or np.any(contacts > caps) or costs @ contacts > budget_cents:
        raise RuntimeError("Optimizer returned infeasible plan")
    return [
        dict(mode=mode, campaign=row["campaign"], eligible=bool(caps[i]),
             max_contacts=int(caps[i]), allocated_contacts=int(contacts[i]),
             allocated_spend_usd=float(costs[i] * contacts[i] / 100),
             projected_net_profit_usd=float(net_values[i] * contacts[i]),
             projected_point_net_profit_usd=float(
                 (row["incremental_gp_per_customer"] - row["cost_per_customer_usd"]) * contacts[i]))
        for i, row in enumerate(results)
    ]
