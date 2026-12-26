"""Compute deterministic row counts and content fingerprints for all reporting tables."""
from argparse import ArgumentParser
from pathlib import Path
import json
import os
from psycopg2 import sql
from load_data import connect

GRAINS = {
    "dim_customers": ["customer_id"],
    "dim_products": ["product_id"],
    "fct_orders": ["order_id"],
    "fct_sales": ["order_item_id"],
    "mart_daily_sales": ["order_date", "region", "channel"],
    "mart_product_performance": ["product_id"],
    "mart_customer_value": ["customer_id"],
    "mart_monthly_sales": ["sales_month"],
}

def snapshot():
    schema = os.getenv("DB_SCHEMA", "analytics") + "_marts"
    connection = connect()
    result = {}
    try:
        with connection, connection.cursor() as cursor:
            for name, keys in GRAINS.items():
                query = sql.SQL(
                    "select count(*), md5(coalesce(string_agg(md5(row_to_json(t)::text), '' order by {}), '')) from {} t"
                ).format(sql.SQL(", ").join(map(sql.Identifier, keys)), sql.Identifier(schema, name))
                cursor.execute(query)
                rows, fingerprint = cursor.fetchone()
                result[name] = {"row_count": rows, "content_fingerprint": fingerprint}
    finally:
        connection.close()
    return result

if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(snapshot(), indent=2) + "\n")
