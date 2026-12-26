"""Atomic raw snapshot ingestion; invalid business records are left for dbt tests."""
import os
from argparse import ArgumentParser
from pathlib import Path
import psycopg2
from psycopg2 import sql
from generate_data import COLUMNS

SCHEMAS = {
    "customers": "customer_id bigint, region text, signup_date date, segment text",
    "products": "product_id bigint, category text, product_name text, list_price_cents bigint, unit_cost_cents bigint",
    "orders": "order_id bigint, customer_id bigint, order_date date, status text, channel text, order_total_cents bigint",
    "order_items": "order_item_id bigint, order_id bigint, product_id bigint, quantity integer, unit_price_cents bigint, unit_discount_cents bigint, unit_cost_cents bigint",
    "payments": "payment_id bigint, order_id bigint, payment_status text, payment_method text, amount_cents bigint",
    "returns": "return_id bigint, order_item_id bigint, return_date date, quantity integer, refund_cents bigint",
}

def connect():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        user=os.getenv("DB_USER", "retail"),
        password=os.getenv("DB_PASSWORD", "retail_local"),
        dbname=os.getenv("DB_NAME", "retail"),
        connect_timeout=10,
    )

def load(directory: Path):
    counts = {}
    conn = connect()
    try:
        with conn, conn.cursor() as cursor:
            cursor.execute("create schema if not exists retail_raw")
            for name, ddl in SCHEMAS.items():
                relation = sql.Identifier("retail_raw", name)
                cursor.execute(sql.SQL("create table if not exists {} (" + ddl + ", _loaded_at timestamptz not null default current_timestamp)").format(relation))
                cursor.execute(sql.SQL("truncate table {}").format(relation))
                columns = sql.SQL(", ").join(map(sql.Identifier, COLUMNS[name]))
                statement = sql.SQL("copy {} ({}) from stdin with (format csv, header true)").format(relation, columns)
                # Reject mismatched headers before COPY (which otherwise reads by position).
                import csv
                with (directory / f"{name}.csv").open(encoding="utf-8", newline="") as f:
                    if next(csv.reader(f)) != COLUMNS[name]:
                        raise ValueError(f"Unexpected CSV header in {name}.csv")
                    f.seek(0)
                    cursor.copy_expert(statement.as_string(conn), f)
                cursor.execute(sql.SQL("select count(*) from {}").format(relation))
                counts[name] = cursor.fetchone()[0]
            print("Loaded raw rows:", counts)
    finally:
        conn.close()
    return counts

if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("data"))
    load(parser.parse_args().input)
