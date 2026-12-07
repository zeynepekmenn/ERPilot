import unittest

from backend.ai_engine.erp_decision_engine import make_erp_decision


class ERPDecisionEngineTests(unittest.TestCase):
    def test_supplier_delay_is_mitigated_after_five_days(self) -> None:
        decision = make_erp_decision(
            {
                "rule_type": "SupplierDelay",
                "purchase_order_id": 41,
                "order_number": "PO-2026-99001",
                "product_name": "Supplier Delay Demo Product",
                "supplier_name": "Demo Supplier",
                "quantity": 120,
                "delay_days": 7,
            }
        )

        self.assertEqual(
            decision["action"],
            "MitigateSupplierDelayRisk",
        )
        self.assertEqual(decision["priority"], "High")
        self.assertFalse(decision["requires_approval"])
        self.assertEqual(decision["entity_id"], 41)

    def test_critical_supplier_delay_runs_mitigation(self) -> None:
        decision = make_erp_decision(
            {
                "rule_type": "SupplierDelay",
                "order_number": "PO-2026-99001",
                "delay_days": 12,
            }
        )

        self.assertEqual(
            decision["action"],
            "MitigateSupplierDelayRisk",
        )
        self.assertEqual(decision["priority"], "Critical")

    def test_price_anomaly_holds_purchase_order(self) -> None:
        decision = make_erp_decision(
            {
                "rule_type": "PriceAnomaly",
                "purchase_order_id": 51,
                "order_number": "PO-2026-99103",
                "product_name": "Price Anomaly Demo Product",
                "supplier_name": "Demo Supplier",
                "historical_average": 1050.0,
                "latest_unit_cost": 1800.0,
                "increase_percentage": 71.43,
            }
        )

        self.assertEqual(
            decision["action"],
            "HoldPurchaseOrderAndRequestApproval",
        )
        self.assertEqual(decision["priority"], "Critical")
        self.assertTrue(decision["requires_approval"])
        self.assertEqual(decision["entity_id"], 51)

    def test_price_change_below_threshold_does_nothing(self) -> None:
        decision = make_erp_decision(
            {
                "rule_type": "PriceAnomaly",
                "historical_average": 1000.0,
                "latest_unit_cost": 1200.0,
                "increase_percentage": 20.0,
            }
        )

        self.assertEqual(decision["action"], "NoAction")
        self.assertFalse(decision["requires_approval"])

    def test_existing_demand_spike_decision_is_preserved(self) -> None:
        decision = make_erp_decision(
            {
                "rule_type": "DemandSpike",
                "product_id": 1,
                "product_name": "HyperX Pulsefire Haste",
                "recent_sales": 55,
                "current_stock": 8,
                "lookback_hours": 48,
            }
        )

        self.assertEqual(
            decision["action"],
            "CreateEmergencyPurchaseOrder",
        )
        self.assertEqual(decision["recommended_quantity"], 47)
        self.assertTrue(decision["requires_approval"])


if __name__ == "__main__":
    unittest.main()
