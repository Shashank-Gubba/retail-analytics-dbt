import unittest
from datetime import date, timedelta

from experiment import Campaign, Order, allocate_budget, analyze, holm_adjust, simulate, welch
from run import replay


class ExperimentTests(unittest.TestCase):
    def test_randomization_keeps_nonbuyers_and_no_control_exposure(self):
        start = date(2026, 10, 1)
        sample = Order(1, start - timedelta(days=1), 10000, 5000)
        campaigns = (Campaign("A", 100, 1.0), Campaign("B", 200, 0.0))
        a, events, extras, spend, outcomes = simulate(range(1, 41), [sample], start, start, 5, campaigns)
        self.assertEqual(len(a), 40)
        self.assertEqual(len({r["customer_id"] for r in a}), 40)
        self.assertEqual(len(events), 20)
        self.assertEqual(len(extras), 10)
        self.assertEqual(sum(r["spend_cents"] for r in spend), 3000)
        self.assertEqual(sum(r["converted"] for r in outcomes), 10)
        treated = {r["customer_id"] for r in a if r["arm"] == "treatment"}
        self.assertEqual({r["customer_id"] for r in events}, treated)
        self.assertTrue(all(r["customer_id"] in treated for r in extras))
        self.assertEqual(simulate(range(1, 41), [sample], start, start, 5, campaigns),
                         (a, events, extras, spend, outcomes))

    def test_returns_adjusted_baseline_only_within_window(self):
        start = date(2026, 10, 1)
        orders = [Order(1, start - timedelta(days=1), 10000, 3000),
                  Order(1, start, 5000, 1000),
                  Order(1, start + timedelta(days=1), 4000, 1200)]
        *_, outcomes = simulate(range(1, 9), orders, start, start, 42,
                                (Campaign("A", 100, 0.0),))
        customer = next(r for r in outcomes if r["customer_id"] == 1)
        self.assertEqual(customer["completed_orders"], 1)
        self.assertEqual(customer["net_sales_cents"], 5000)
        self.assertEqual(customer["gross_profit_cents"], 1000)

    def test_intent_to_treat_economics_and_zero_customers(self):
        # 2 customers per arm, including one zero-order control.
        outcomes = []
        for cid, (arm, sales, profit) in enumerate([
            ("control", 0, 0), ("control", 10000, 4000),
            ("treatment", 20000, 8000), ("treatment", 10000, 4000),
        ]):
            outcomes.append(dict(customer_id=cid, campaign="A", arm=arm,
                                 converted=int(sales > 0), net_sales_cents=sales,
                                 gross_profit_cents=profit))
        row = analyze(outcomes, [dict(campaign="A", spend_cents=2000)])[0]
        self.assertAlmostEqual(row["conversion_lift_pp"], 50)
        self.assertAlmostEqual(row["estimated_incremental_gp_usd"], 80)
        self.assertAlmostEqual(row["estimated_net_incremental_profit_usd"], 60)
        self.assertAlmostEqual(row["incremental_profit_roi"], 3)
        self.assertAlmostEqual(row["incremental_roas"], 10)
        self.assertFalse(row["profitable_with_confidence"])

    def test_reject_duplicate_assignment(self):
        row = dict(customer_id=1, campaign="A", arm="control", converted=0,
                   net_sales_cents=0, gross_profit_cents=0)
        with self.assertRaisesRegex(ValueError, "multiple"):
            analyze([row, row.copy()], [dict(campaign="A", spend_cents=100)])

    def test_welch_zero_and_nonzero(self):
        diff, p, low, high = welch([1, 2, 3, 4], [1, 2, 3, 4])
        self.assertAlmostEqual(diff, 0)
        self.assertAlmostEqual(p, 1)
        self.assertLess(low, 0)
        self.assertGreater(high, 0)
        diff, p, low, high = welch([1, 2, 3, 4], [11, 12, 13, 14])
        self.assertAlmostEqual(diff, 10)
        self.assertLess(p, .05)
        self.assertGreater(low, 0)
        self.assertIsNone(welch([0, 0], [1, 1])[2])

    def test_holm(self):
        self.assertEqual(holm_adjust([.01, .04, .03]), [.03, .06, .06])

    @staticmethod
    def campaign(name, cost, gp, bound, eligible=True, n=5):
        return dict(campaign=name, cost_per_customer_usd=cost, incremental_gp_per_customer=gp,
                    simultaneous_gp_lower_bound=bound, profitable_with_confidence=eligible,
                    treatment_n=n)

    def test_integer_optimization_beats_naive_roi_sort(self):
        # With $6: campaign B x2 earns $8; A x1 earns $6 with $2 stranded.
        rows = [self.campaign("A", 4, 10, 10), self.campaign("B", 3, 7, 7)]
        result = allocate_budget(rows, 600)
        self.assertEqual([r["allocated_contacts"] for r in result], [0, 2])
        self.assertEqual(sum(r["allocated_spend_usd"] for r in result), 6)

    def test_budget_cap_and_confidence_gate(self):
        rows = [self.campaign("A", 2, 6, 4, n=3),
                self.campaign("B", 3, 10, 1, eligible=False)]
        result = allocate_budget(rows, 10000)
        self.assertEqual([r["allocated_contacts"] for r in result], [3, 0])
        self.assertEqual(sum(r["allocated_spend_usd"] for r in result), 6)
        self.assertEqual(sum(r["allocated_contacts"] for r in allocate_budget(rows, 0)), 0)
        self.assertGreater(allocate_budget(rows, 10000, "point_estimate")[1]["allocated_contacts"], 0)

    def test_full_v1_replay_reconciles_published_metrics(self):
        customers, orders = replay(100000, 42, date(2026, 12, 19))
        self.assertEqual(len(customers), 10000)
        self.assertEqual(len(orders), 92099)
        self.assertEqual(sum(o.net_sales_cents for o in orders), 8960598074)
        self.assertEqual(sum(o.gross_profit_cents for o in orders), 4129909928)


if __name__ == "__main__":
    unittest.main()
