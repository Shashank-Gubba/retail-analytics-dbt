"""Generate synthetic retailer CSV files, with an optional repeatable bad-data batch."""
from argparse import ArgumentParser
from datetime import date, timedelta
from pathlib import Path
import csv
import random

COLUMNS = {
    "customers": ["customer_id", "region", "signup_date", "segment"],
    "products": ["product_id", "category", "product_name", "list_price_cents", "unit_cost_cents"],
    "orders": ["order_id", "customer_id", "order_date", "status", "channel", "order_total_cents"],
    "order_items": ["order_item_id", "order_id", "product_id", "quantity", "unit_price_cents", "unit_discount_cents", "unit_cost_cents"],
    "payments": ["payment_id", "order_id", "payment_status", "payment_method", "amount_cents"],
    "returns": ["return_id", "order_item_id", "return_date", "quantity", "refund_cents"],
}

def generate(n_orders: int, seed: int, end_date: date, dirty: bool = False):
    if n_orders < 100:
        raise ValueError("Use at least 100 orders.")
    rng = random.Random(seed)
    tables = {name: [] for name in COLUMNS}
    start = end_date - timedelta(days=364)
    regions = ["Northeast", "Midwest", "South", "West"]
    categories = ["Apparel", "Beauty", "Electronics", "Home", "Grocery", "Sports"]
    n_customers = max(50, min(10000, n_orders // 8))
    for i in range(1, n_customers + 1):
        tables["customers"].append([i, rng.choice(regions), start - timedelta(days=rng.randint(1, 730)), rng.choice(["standard", "loyalty", "premium"])])
    products = {}
    for i in range(1, 301):
        price = rng.randint(500, 35000)
        cost = int(price * rng.uniform(.35, .65))
        category = categories[(i-1) % len(categories)]
        products[i] = (price, cost)
        tables["products"].append([i, category, f"{category} product {i:03d}", price, cost])

    item_id = return_id = 0
    # Keep one guaranteed completed order with a return for deterministic fixtures.
    for order_id in range(1, n_orders + 1):
        customer = rng.randint(1, n_customers)
        order_date = start if order_id == 1 else start + timedelta(days=rng.randrange(365))
        status = "completed" if order_id == 1 else rng.choices(["completed", "cancelled", "pending"], [92, 5, 3])[0]
        channel = rng.choices(["online", "store"], [60, 40])[0]
        total = 0
        for product_id in rng.sample(range(1, 301), rng.randint(1, 4)):
            item_id += 1
            price, cost = products[product_id]
            qty = rng.randint(1, 4)
            discount = int(price * rng.choice([0, 0, .05, .10, .20]))
            amount = qty * (price - discount)
            total += amount
            tables["order_items"].append([item_id, order_id, product_id, qty, price, discount, cost])
            if status == "completed" and (item_id == 1 or rng.random() < .06):
                max_delay = (end_date - order_date).days
                if max_delay >= 1:
                    returned = rng.randint(1, qty)
                    return_id += 1
                    tables["returns"].append([return_id, item_id, order_date + timedelta(days=rng.randint(1, min(30, max_delay))), returned, returned * (price - discount)])
        tables["orders"].append([order_id, customer, order_date, status, channel, total])
        payment_status = {"completed": "captured", "cancelled": "voided", "pending": "pending"}[status]
        tables["payments"].append([order_id, order_id, payment_status, rng.choice(["card", "cash", "wallet"]), total if status == "completed" else 0])
    if dirty:
        # Each defect deliberately bypasses raw primary/foreign-key constraints.
        tables["orders"].append(tables["orders"][0].copy())  # duplicate order
        tables["customers"][1][1] = None                     # missing region
        tables["orders"][1][1] = n_customers + 99            # orphan customer
        tables["orders"][2][3] = "unknown"                   # invalid status
        tables["products"][1][3] = -100                      # negative listed price
        tables["payments"][0][4] += 100                     # payment mismatch
        tables["returns"][0][3] = 999                        # excessive return
        tables["returns"][0][4] += 1                         # refund mismatch
    return tables

def write_csvs(tables, directory: Path):
    directory.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        with (directory / f"{name}.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(COLUMNS[name])
            writer.writerows(rows)
    return {name: len(rows) for name, rows in tables.items()}

def main():
    parser = ArgumentParser()
    parser.add_argument("--orders", type=int, default=100000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    parser.add_argument("--dirty", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("data"))
    args = parser.parse_args()
    print(write_csvs(generate(args.orders, args.seed, args.as_of, args.dirty), args.output))

if __name__ == "__main__":
    main()
