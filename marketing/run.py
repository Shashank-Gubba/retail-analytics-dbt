"""Run the marketing experiment from a V1 replay or read-only dbt marts."""
import argparse
import csv
import json
import os
import sys
from collections import defaultdict
from dataclasses import asdict
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from experiment import CAMPAIGNS, Order, allocate_budget, analyze, simulate

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def replay(orders_requested, seed, as_of):
    # Reuse the V1 generator unchanged. Reconstruct its completed-order mart at
    # identical grain and in cents, following int_order_items / fct_orders.
    from generate_data import generate
    tables = generate(orders_requested, seed, as_of, dirty=False)
    refunds = defaultdict(lambda: [0, 0])
    for _, item_id, _, quantity, amount in tables["returns"]:
        refunds[item_id][0] += quantity
        refunds[item_id][1] += amount
    totals = defaultdict(lambda: [0, 0])
    for item_id, order_id, _, quantity, price, discount, cost in tables["order_items"]:
        returned, refund = refunds[item_id]
        sales = quantity * (price - discount) - refund
        profit = sales - (quantity - returned) * cost
        totals[order_id][0] += sales
        totals[order_id][1] += profit
    customers = {row[0]: row[2] for row in tables["customers"]}
    orders = [Order(cid, day, *totals[oid]) for oid, cid, day, status, _, _ in tables["orders"]
              if status == "completed"]
    return customers, orders


def warehouse():
    # Only read the previously published V1 marts, not the potentially dirty raw snapshot.
    from load_data import connect
    from psycopg2 import sql
    schema = os.getenv("DB_SCHEMA", "analytics") + "_marts"
    connection = connect()
    connection.set_session(readonly=True, isolation_level="REPEATABLE READ")
    try:
        with connection, connection.cursor() as cursor:
            cursor.execute(sql.SQL("select customer_id, signup_date from {}").format(
                sql.Identifier(schema, "dim_customers")))
            customer_rows = cursor.fetchall()
            customers = dict(customer_rows)
            if len(customers) != len(customer_rows):
                raise ValueError("Duplicate customers in input mart")
            cursor.execute(sql.SQL("""
                select order_id, customer_id, order_date, net_sales_usd, gross_profit_usd
                from {} order by order_id
            """).format(sql.Identifier(schema, "fct_orders")))
            raw_orders = cursor.fetchall()
            if len({row[0] for row in raw_orders}) != len(raw_orders):
                raise ValueError("Duplicate orders in input mart")
            orders = [Order(cid, day, int(sales * 100), int(profit * 100))
                      for _, cid, day, sales, profit in raw_orders]
        return customers, orders
    finally:
        connection.close()


def write_rows(path, rows, fields=None):
    if fields is None:
        fields = list(rows[0])
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def run(args):
    cents = args.budget * 100
    if not cents.is_finite() or cents < 0 or cents != cents.to_integral_value():
        raise ValueError("Budget must be a nonnegative dollar amount with at most two decimals")
    if args.source == "replay":
        customers, orders = replay(args.orders, args.data_seed, args.as_of)
    else:
        customers, orders = warehouse()
    # Returns in V1 can arrive up to 30 days after purchase. Leave a full 30-day
    # buffer before the snapshot date and require a same-length donor window.
    if not orders or any(o.customer_id not in customers for o in orders):
        raise ValueError("Empty or orphaned completed orders")
    latest_order = max(o.order_date for o in orders)
    if latest_order > args.as_of:
        raise ValueError("Input contains orders after --as-of")
    if args.source == "warehouse" and latest_order != args.as_of:
        raise ValueError("Warehouse snapshot must end on --as-of; use the date of the clean V1 run")
    end = args.as_of - timedelta(days=30)
    start = end - timedelta(days=27)
    if min(o.order_date for o in orders) > start - timedelta(days=28):
        raise ValueError("Input does not cover the pre-pilot window")
    eligible = [cid for cid, signup in customers.items() if signup <= start]
    assignments, events, extra_orders, spend, outcomes = simulate(
        eligible, orders, start, end, args.seed)
    results = analyze(outcomes, spend)
    allocation = allocate_budget(results, int(cents), "conservative")
    point = allocate_budget(results, int(cents), "point_estimate")

    output = args.output
    # A fresh report directory prevents stale files masquerading as results.
    output.mkdir(parents=True, exist_ok=False)
    write_rows(output / "campaigns.csv", [
        {**asdict(c), "start_date": start.isoformat(), "end_date": end.isoformat()}
        for c in CAMPAIGNS])
    write_rows(output / "experiment_assignments.csv", assignments)
    write_rows(output / "campaign_events.csv", events)
    write_rows(output / "simulated_orders.csv", extra_orders,
               ["customer_id", "campaign", "order_date", "net_sales_cents", "gross_profit_cents"])
    write_rows(output / "campaign_spend.csv", spend)
    write_rows(output / "customer_outcomes.csv", outcomes)
    write_rows(output / "campaign_results.csv", results)
    write_rows(output / "budget_allocation.csv", allocation + point)
    summary = dict(
        note="Simulated campaign responses, not measured historical marketing impact.",
        source=args.source, as_of=args.as_of.isoformat(), experiment_seed=args.seed,
        data_seed=args.data_seed if args.source == "replay" else None,
        pilot_start=start.isoformat(), pilot_end=end.isoformat(),
        customers=len(customers), completed_historical_orders=len(orders),
        historical_sales_usd=sum(o.net_sales_cents for o in orders) / 100,
        historical_gross_profit_usd=sum(o.gross_profit_cents for o in orders) / 100,
        randomized_customers=len(assignments), simulated_incremental_orders=len(extra_orders),
        total_pilot_spend_usd=sum(s["spend_cents"] for s in spend) / 100,
        next_pilot_budget_usd=float(args.budget),
        plans=[dict(mode=mode, spent_usd=sum(r["allocated_spend_usd"] for r in rows),
                    unspent_usd=float(args.budget) - sum(r["allocated_spend_usd"] for r in rows),
                    projected_net_profit_usd=sum(r["projected_net_profit_usd"] for r in rows),
                    projected_point_net_profit_usd=sum(r["projected_point_net_profit_usd"] for r in rows))
               for mode, rows in [("conservative", allocation), ("point_estimate", point)]],
    )
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["replay", "warehouse"], default="replay")
    parser.add_argument("--orders", type=int, default=100_000)
    parser.add_argument("--data-seed", type=int, default=42)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date(2026, 12, 19))
    parser.add_argument("--budget", type=Decimal, default=Decimal("6000"))
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
