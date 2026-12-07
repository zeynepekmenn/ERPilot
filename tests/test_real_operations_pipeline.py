import os
import unittest
from unittest.mock import patch
from datetime import timedelta
from decimal import Decimal

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ.pop("BULUTISTAN_API_KEY", None)
os.environ.pop("BULUTISTAN_MODEL", None)

from fastapi.testclient import TestClient

from backend.config import settings
from backend.database.database import SessionLocal, engine
from backend.main import app
from backend.models import Base
from backend.models.agent_alert import AgentAlert
from backend.models.approval_request import ApprovalRequest
from backend.models.audit_event import AuditEvent
from backend.models.base import utc_now
from backend.models.inbound_event import InboundEvent
from backend.models.inventory import Inventory
from backend.models.outbound_email import OutboundEmail
from backend.models.price_proposal import PriceProposal
from backend.models.purchase_order import PurchaseOrder
from backend.models.sales_order import SalesOrder
from backend.models.stock_movement import StockMovement
from backend.services.operations_service import (
    adjust_inventory,
    create_completed_sale,
    create_customer,
    create_product,
    create_purchase_order,
    create_supplier,
    create_warehouse,
    upsert_product_supplier,
)


class RealOperationsPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)
        self.previous_api_key = settings.erpilot_api_key
        settings.erpilot_api_key = "integration-test-key"
        self.client = TestClient(app)
        self.client.headers.update(
            {"X-ERPilot-Key": "integration-test-key"}
        )

    def tearDown(self) -> None:
        self.client.close()
        settings.erpilot_api_key = self.previous_api_key
        Base.metadata.drop_all(bind=engine)

    def _master_data(self, initial_stock: int) -> dict:
        db = SessionLocal()
        try:
            primary = create_supplier(
                db,
                supplier_name="Gerçek Birincil Tedarikçi",
                contact_name="Satın Alma",
                email="primary-real@example.com",
                phone=None,
                lead_time_days=7,
                actor="integration-test",
                source="TestFixture",
            )
            alternative = create_supplier(
                db,
                supplier_name="Gerçek Alternatif Tedarikçi",
                contact_name="Satın Alma",
                email="alternative-real@example.com",
                phone=None,
                lead_time_days=2,
                actor="integration-test",
                source="TestFixture",
            )
            customer = create_customer(
                db,
                customer_name="Gerçek Müşteri",
                customer_type="Corporate",
                email="customer-real@example.com",
                phone=None,
                city="İstanbul",
                country="Türkiye",
                actor="integration-test",
                source="TestFixture",
            )
            warehouse = create_warehouse(
                db,
                warehouse_name="Gerçek Depo",
                city="İstanbul",
                country="Türkiye",
                actor="integration-test",
                source="TestFixture",
            )
            product = create_product(
                db,
                supplier_id=primary.supplier_id,
                sku="REAL-SKU-001",
                product_name="Gerçek Operasyon Ürünü",
                category="Test",
                unit_price=Decimal("2000.00"),
                reorder_level=10,
                actor="integration-test",
                source="TestFixture",
            )
            upsert_product_supplier(
                db,
                product_id=product.product_id,
                supplier_id=primary.supplier_id,
                unit_cost=Decimal("1000.00"),
                lead_time_days=7,
                minimum_order_quantity=1,
                is_preferred=True,
                actor="integration-test",
                source="TestFixture",
            )
            upsert_product_supplier(
                db,
                product_id=product.product_id,
                supplier_id=alternative.supplier_id,
                unit_cost=Decimal("1050.00"),
                lead_time_days=2,
                minimum_order_quantity=1,
                is_preferred=False,
                actor="integration-test",
                source="TestFixture",
            )
            adjust_inventory(
                db,
                product_id=product.product_id,
                warehouse_id=warehouse.warehouse_id,
                quantity_delta=initial_stock,
                reserved_delta=0,
                reason="Gerçek açılış stok sayımı",
                reference="COUNT-REAL-001",
                actor="integration-test",
                source="TestFixture",
            )
            db.commit()
            return {
                "primary_id": primary.supplier_id,
                "alternative_id": alternative.supplier_id,
                "customer_id": customer.customer_id,
                "warehouse_id": warehouse.warehouse_id,
                "product_id": product.product_id,
            }
        finally:
            db.close()

    def test_real_sale_drives_demand_spike_and_stock_ledger(self) -> None:
        data = self._master_data(initial_stock=61)
        response = self.client.post(
            "/sales-orders/completed",
            headers={"X-ERPilot-Key": "integration-test-key"},
            json={
                "idempotency_key": "sale-real-0001",
                "order_number": "SO-REAL-0001",
                "customer_id": data["customer_id"],
                "warehouse_id": data["warehouse_id"],
                "items": [
                    {
                        "product_id": data["product_id"],
                        "quantity": 55,
                    }
                ],
                "actor": "cashier@example.com",
                "source": "POS",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["triggered_case_count"], 1)
        self.assertEqual(
            body["rule_outcomes"][0]["status"],
            "PendingApproval",
        )

        db = SessionLocal()
        try:
            sale = db.query(SalesOrder).one()
            inventory = db.query(Inventory).one()
            sale_movement = (
                db.query(StockMovement)
                .filter(StockMovement.movement_type == "Sale")
                .one()
            )
            emergency_order = (
                db.query(PurchaseOrder)
                .filter(
                    PurchaseOrder.created_by.like(
                        "ERPilot:DemandSpike:REAL:%"
                    )
                )
                .one()
            )
            self.assertEqual(sale.order_number, "SO-REAL-0001")
            self.assertEqual(inventory.quantity_on_hand, 6)
            self.assertEqual(sale_movement.quantity, -55)
            self.assertEqual(emergency_order.quantity, 49)
            self.assertEqual(
                emergency_order.status,
                "PendingApproval",
            )
            self.assertEqual(
                db.query(InboundEvent).one().status,
                "Processed",
            )
            event_types = {
                row.event_type for row in db.query(AuditEvent).all()
            }
            self.assertIn("CompletedSaleRecorded", event_types)
            self.assertIn(
                "AutonomousPurchaseOrderCreated",
                event_types,
            )
            alert = db.query(AgentAlert).one()
            self.assertEqual(alert.scenario_name, "DemandSpike")
            self.assertEqual(alert.status, "PendingApproval")
            self.assertEqual(
                alert.source_reference,
                emergency_order.order_number,
            )
        finally:
            db.close()

        overview_response = self.client.get(
            "/operations/overview?limit=20"
        )
        self.assertEqual(
            overview_response.status_code,
            200,
            overview_response.text,
        )
        overview = overview_response.json()
        self.assertEqual(overview["database"]["status"], "Connected")
        self.assertEqual(len(overview["inventory"]), 1)
        self.assertEqual(
            overview["inventory"][0]["warehouse_name"],
            "Gerçek Depo",
        )
        self.assertEqual(
            overview["inventory"][0]["warehouse_city"],
            "İstanbul",
        )
        inventory_response = self.client.get("/inventory")
        self.assertEqual(
            inventory_response.status_code,
            200,
            inventory_response.text,
        )
        inventory_payload = inventory_response.json()
        self.assertEqual(len(inventory_payload["data"]), 1)
        self.assertEqual(
            inventory_payload["data"][0]["available_quantity"],
            6,
        )
        self.assertEqual(len(overview["activities"]), 1)
        activity = overview["activities"][0]
        self.assertEqual(
            activity["agent"]["decision"],
            "CreateEmergencyPurchaseOrder",
        )
        self.assertEqual(
            activity["order"]["status"],
            "PendingApproval",
        )
        supplier_options = activity["demand_spike_approval"][
            "supplier_options"
        ]
        self.assertEqual(len(supplier_options), 2)
        self.assertTrue(supplier_options[0]["recommended"])
        self.assertEqual(
            supplier_options[0]["supplier_id"],
            data["alternative_id"],
        )
        self.assertTrue(activity["sql_effects"])
        self.assertEqual(
            activity["current_inventory"][0]["quantity_on_hand"],
            6,
        )

    def test_verified_delay_waits_for_human_then_creates_backup(self) -> None:
        data = self._master_data(initial_stock=200)
        db = SessionLocal()
        try:
            create_completed_sale(
                db,
                order_number="SO-REAL-DEMAND-0001",
                customer_id=data["customer_id"],
                warehouse_id=data["warehouse_id"],
                items=[
                    {
                        "product_id": data["product_id"],
                        "quantity": 180,
                    }
                ],
                occurred_at=utc_now(),
                use_reserved_stock=False,
                actor="integration-test",
                source="TestFixture",
            )
            old_date = utc_now() + timedelta(days=1)
            new_date = utc_now() + timedelta(days=7)
            source_order, _ = create_purchase_order(
                db,
                order_number="PO-REAL-DELAY-0001",
                product_id=data["product_id"],
                supplier_id=data["primary_id"],
                quantity=50,
                unit_cost=Decimal("1000.00"),
                status="Approved",
                order_date=utc_now(),
                expected_delivery_date=old_date,
                actor="buyer@example.com",
                source="ProcurementSystem",
            )
            db.commit()
            source_order_id = source_order.purchase_order_id
        finally:
            db.close()

        response = self.client.post(
            "/supplier-events/delivery-delays",
            headers={"X-ERPilot-Key": "integration-test-key"},
            json={
                "idempotency_key": "delay-real-0001",
                "order_number": "PO-REAL-DELAY-0001",
                "sender_email": "primary-real@example.com",
                "old_delivery_date": old_date.isoformat(),
                "new_delivery_date": new_date.isoformat(),
                "actor": "primary-real@example.com",
                "source": "SupplierPortal",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)

        db = SessionLocal()
        try:
            source = db.get(PurchaseOrder, source_order_id)
            backups_before_approval = (
                db.query(PurchaseOrder)
                .filter(
                    PurchaseOrder.created_by.like(
                        "ERPilot:SupplierDelay:REAL:%"
                    )
                )
                .count()
            )
            self.assertEqual(source.status, "Approved")
            self.assertEqual(
                source.expected_delivery_date.date(),
                old_date.date(),
            )
            self.assertEqual(backups_before_approval, 0)
            approval = db.query(ApprovalRequest).one()
            self.assertEqual(approval.status, "Pending")
            approval_request_id = approval.approval_request_id
            event_types = {
                row.event_type for row in db.query(AuditEvent).all()
            }
            self.assertIn(
                "SupplierDelayApprovalRequested",
                event_types,
            )
            alert = db.query(AgentAlert).one()
            self.assertEqual(alert.scenario_name, "SupplierDelay")
            self.assertEqual(alert.status, "PendingApproval")
        finally:
            db.close()

        resolution = self.client.post(
            f"/supplier-delay-approvals/{approval_request_id}/resolve",
            headers={"X-ERPilot-Key": "integration-test-key"},
            json={
                "choice": "order_from_alternative",
                "supplier_id": data["alternative_id"],
                "actor": "buyer@example.com",
            },
        )
        self.assertEqual(resolution.status_code, 200, resolution.text)

        db = SessionLocal()
        try:
            source = db.get(PurchaseOrder, source_order_id)
            backup = (
                db.query(PurchaseOrder)
                .filter(
                    PurchaseOrder.created_by.like(
                        "ERPilot:SupplierDelay:REAL:%"
                    )
                )
                .one()
            )
            self.assertEqual(source.status, "Cancelled")
            self.assertEqual(backup.supplier_id, data["alternative_id"])
            self.assertEqual(backup.quantity, 50)
            self.assertEqual(backup.status, "Ordered")
            self.assertEqual(db.query(OutboundEmail).count(), 0)
            approval = db.get(ApprovalRequest, approval_request_id)
            self.assertEqual(approval.status, "ApprovedAlternative")
            alert = db.query(AgentAlert).one()
            self.assertEqual(alert.status, "Completed")
            event_types = {
                row.event_type for row in db.query(AuditEvent).all()
            }
            self.assertIn(
                "SupplierDelayReplacementOrderCreated",
                event_types,
            )
            self.assertIn(
                "SupplierDelaySourceOrderCancelled",
                event_types,
            )
        finally:
            db.close()

    def test_real_price_proposal_holds_po_and_opens_approval(self) -> None:
        data = self._master_data(initial_stock=10)
        db = SessionLocal()
        try:
            purchase_order, _ = create_purchase_order(
                db,
                order_number="PO-REAL-PRICE-0001",
                product_id=data["product_id"],
                supplier_id=data["primary_id"],
                quantity=20,
                unit_cost=Decimal("1000.00"),
                status="Approved",
                order_date=utc_now(),
                expected_delivery_date=utc_now()
                + timedelta(days=7),
                actor="buyer@example.com",
                source="ProcurementSystem",
            )
            db.commit()
            purchase_order_id = purchase_order.purchase_order_id
        finally:
            db.close()

        response = self.client.post(
            "/supplier-events/price-proposals",
            headers={"X-ERPilot-Key": "integration-test-key"},
            json={
                "idempotency_key": "price-real-0001",
                "order_number": "PO-REAL-PRICE-0001",
                "sender_email": "primary-real@example.com",
                "old_unit_cost": 1000,
                "proposed_unit_cost": 1800,
                "currency": "TRY",
                "actor": "primary-real@example.com",
                "source": "SupplierPortal",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["anomaly_detected"])

        db = SessionLocal()
        try:
            purchase_order = db.get(
                PurchaseOrder,
                purchase_order_id,
            )
            proposal = db.query(PriceProposal).one()
            approval = db.query(ApprovalRequest).one()
            self.assertEqual(purchase_order.status, "OnHold")
            self.assertEqual(
                purchase_order.unit_cost,
                Decimal("1000.00"),
            )
            self.assertEqual(proposal.status, "PendingApproval")
            self.assertEqual(
                proposal.proposed_unit_cost,
                Decimal("1800.00"),
            )
            self.assertEqual(approval.status, "Pending")
            event_types = {
                row.event_type for row in db.query(AuditEvent).all()
            }
            self.assertIn(
                "SupplierPriceProposalReceived",
                event_types,
            )
            self.assertIn(
                "PurchaseOrderHeldForPriceAnomaly",
                event_types,
            )
            self.assertIn("ApprovalRequestCreated", event_types)
            self.assertIn(
                "PriceProposalSentForApproval",
                event_types,
            )
            alert = db.query(AgentAlert).one()
            self.assertEqual(alert.scenario_name, "PriceAnomaly")
            self.assertEqual(alert.status, "PendingApproval")

            response = self.client.get("/alerts")
            self.assertEqual(response.status_code, 200)
            alerts = response.json()["data"]
            self.assertEqual(len(alerts), 1)
            self.assertEqual(
                alerts[0]["alert_id"],
                alert.alert_id,
            )
        finally:
            db.close()

    def test_bulk_real_import_has_no_ten_product_or_six_po_limit(
        self,
    ) -> None:
        data = self._master_data(initial_stock=10)
        product_response = self.client.post(
            "/master-data/products/bulk",
            headers={"X-ERPilot-Key": "integration-test-key"},
            json={
                "idempotency_key": "bulk-product-real-0001",
                "actor": "catalog@example.com",
                "source": "ERPExport",
                "products": [
                    {
                        "supplier_id": data["primary_id"],
                        "sku": f"REAL-BULK-{index:03d}",
                        "product_name": f"Gerçek Toplu Ürün {index}",
                        "category": "Gerçek Katalog",
                        "unit_price": 2000 + index,
                        "reorder_level": 10,
                    }
                    for index in range(1, 16)
                ],
            },
        )
        self.assertEqual(
            product_response.status_code,
            200,
            product_response.text,
        )
        self.assertEqual(
            product_response.json()["created_count"],
            15,
        )

        po_response = self.client.post(
            "/purchase-orders/bulk",
            headers={"X-ERPilot-Key": "integration-test-key"},
            json={
                "idempotency_key": "bulk-po-real-0001",
                "actor": "buyer@example.com",
                "source": "ERPExport",
                "purchase_orders": [
                    {
                        "order_number": f"PO-REAL-BULK-{index:03d}",
                        "product_id": data["product_id"],
                        "supplier_id": data["primary_id"],
                        "quantity": 10 + index,
                        "unit_cost": 1000,
                        "status": "Approved",
                        "expected_delivery_date": (
                            utc_now() + timedelta(days=7 + index)
                        ).isoformat(),
                    }
                    for index in range(1, 11)
                ],
            },
        )
        self.assertEqual(
            po_response.status_code,
            200,
            po_response.text,
        )
        self.assertEqual(po_response.json()["created_count"], 10)

        products = self.client.get("/master-data").json()["products"]
        purchase_orders = self.client.get(
            "/purchase-orders"
        ).json()["data"]
        self.assertEqual(len(products), 16)
        self.assertEqual(len(purchase_orders), 10)

        db = SessionLocal()
        try:
            self.assertEqual(db.query(InboundEvent).count(), 2)
            self.assertGreaterEqual(db.query(AuditEvent).count(), 30)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
