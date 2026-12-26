"""Assert dirty input is blocked before any mart is rebuilt."""
from argparse import ArgumentParser
from pathlib import Path
import json

def main():
    parser = ArgumentParser()
    parser.add_argument("summary", type=Path)
    args = parser.parse_args()
    summary = json.loads(args.summary.read_text())
    assert summary["outcome"] == "blocked", summary["outcome"]
    assert summary["failed_phase"] == "quality_gate", summary["failed_phase"]
    assert not summary["marts_built"]
    gate = next(p for p in summary["phases"] if p["phase"] == "quality_gate")
    failed = [r["unique_id"].split(".")[2] for r in gate["nonpassing"] if r["status"] == "fail"]
    expected = ["unique_stg_orders_order_id", "not_null_stg_customers_region", "relationships_stg_orders_customer_id",
                "accepted_values_stg_orders_status", "column_range_stg_products_list_price_cents", "payment_reconciliation",
                "return_quantity_bounds", "refund_reconciliation"]
    for name in expected:
        assert any(result.startswith(name) for result in failed), (name, failed)
    print("Expected defects detected; marts step was not executed.")

if __name__ == "__main__":
    main()
