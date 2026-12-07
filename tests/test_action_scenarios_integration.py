import contextlib
import io
import json
import os
import unittest
from unittest.mock import patch
from datetime import timedelta
from decimal import Decimal
from email.message import EmailMessage

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ.pop("BULUTISTAN_API_KEY", None)
os.environ.pop("BULUTISTAN_MODEL", None)

from backend.ai_engine.erp_decision_engine import make_erp_decision
from backend.api.operations import get_operations_overview
from backend.config import settings
from backend.database.database import SessionLocal, engine
from backend.mail_listener.mail_listener import process_email
from backend.models import Base
from backend.models.agent_execution import AgentExecution
from backend.models.agent_message import AgentMessage
from backend.models.approval_request import ApprovalRequest
from backend.models.base import utc_now
from backend.models.customer import Customer
from backend.models.decision_log import DecisionLog
from backend.models.erp_action import ERPAction
from backend.models.inventory import Inventory
from backend.models.order_item import OrderItem
from backend.models.outbound_email import OutboundEmail
from backend.models.product import Product
from backend.models.product_supplier import ProductSupplier
from backend.models.purchase_order import PurchaseOrder
from backend.models.sales_order import SalesOrder
from backend.models.supplier import Supplier
from backend.models.supplier_message import SupplierMessage
from backend.models.warehouse import Warehouse
from backend.rule_engine.rule_engine import process_cases
from backend.tool_calling.tool_executor import execute_tool
from backend.services.erp_action_service import (
    resolve_demand_spike_approval,
    resolve_price_anomaly_approval,
    resolve_supplier_delay_approval,
)


class ActionScenariosIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        Base.metadata.drop_all(bind=engine)
        Base.metadata.create_all(bind=engine)

    def tearDown(self) -> None:
        Base.metadata.drop_all(bind=engine)

    def _fixture(self) -> dict:
        session = SessionLocal()

        try:
            primary = Supplier(
                supplier_name="Primary Supplier",
                email="primary@example.com",
                lead_time_days=7,
                is_active=True,
            )
            alternative = Supplier(
                supplier_name="Alternative Supplier",
                email="alternative@example.com",
                lead_time_days=2,
                is_active=True,
            )
            session.add_all([primary, alternative])
            session.flush()

            product = Product(
                supplier_id=primary.supplier_id,
                sku="ACTION-TEST-001",
                product_name="ERPilot Action Test Product",
                category="Test",
                unit_price=Decimal("2000.00"),
                reorder_level=10,
                is_active=True,
            )
            warehouse = Warehouse(
                warehouse_name="Test Warehouse",
                city="İstanbul",
                country="Türkiye",
                is_active=True,
            )
            customer = Customer(
                customer_name="Test Customer",
                customer_type="Corporate",
                email="customer@example.com",
                country="Türkiye",
                is_active=True,
            )
            session.add_all([product, warehouse, customer])
            session.flush()

            session.add_all(
                [
                    ProductSupplier(
                        product_id=product.product_id,
                        supplier_id=primary.supplier_id,
                        unit_cost=Decimal("1000.00"),
                        lead_time_days=7,
                        minimum_order_quantity=1,
                        is_approved=True,
                        is_preferred=True,
                    ),
                    ProductSupplier(
                        product_id=product.product_id,
                        supplier_id=alternative.supplier_id,
                        unit_cost=Decimal("1050.00"),
                        lead_time_days=2,
                        minimum_order_quantity=1,
                        is_approved=True,
                        is_preferred=False,
                    ),
                    Inventory(
                        product_id=product.product_id,
                        warehouse_id=warehouse.warehouse_id,
                        quantity_on_hand=20,
                        reserved_quantity=0,
                    ),
                ]
            )

            sales_order = SalesOrder(
                order_number="SO-ACTION-TEST-001",
                customer_id=customer.customer_id,
                order_date=utc_now(),
                status="Completed",
                total_amount=Decimal("300000.00"),
            )
            session.add(sales_order)
            session.flush()
            session.add(
                OrderItem(
                    sales_order_id=sales_order.sales_order_id,
                    product_id=product.product_id,
                    quantity=150,
                    unit_price=Decimal("2000.00"),
                    line_total=Decimal("300000.00"),
                )
            )
            session.commit()

            return {
                "product_id": product.product_id,
                "product_name": product.product_name,
                "primary_supplier_id": primary.supplier_id,
                "alternative_supplier_id": alternative.supplier_id,
            }

        finally:
            session.close()

    def _source_purchase_order(
        self,
        fixture: dict,
        *,
        order_number: str,
        expected_delivery_offset_days: int = 1,
    ) -> int:
        session = SessionLocal()

        try:
            purchase_order = PurchaseOrder(
                order_number=order_number,
                product_id=fixture["product_id"],
                supplier_id=fixture["primary_supplier_id"],
                quantity=50,
                unit_cost=Decimal("1500.00"),
                total_amount=Decimal("75000.00"),
                status="Approved",
                order_date=utc_now(),
                expected_delivery_date=(
                    utc_now()
                    + timedelta(
                        days=expected_delivery_offset_days
                    )
                ),
                created_by="IntegrationTest",
            )
            session.add(purchase_order)
            session.commit()
            session.refresh(purchase_order)
            return purchase_order.purchase_order_id

        finally:
            session.close()

    def test_demand_spike_creates_one_pending_po_with_supplier_options(
        self,
    ) -> None:
        fixture = self._fixture()
        case = {
            "rule_type": "DemandSpike",
            "product_id": fixture["product_id"],
            "product_name": fixture["product_name"],
            "recent_sales": 55,
            "current_stock": 8,
            "lookback_hours": 48,
        }
        decision = make_erp_decision(case)

        with contextlib.redirect_stdout(io.StringIO()):
            first_result = execute_tool(case, decision)
            second_result = execute_tool(case, decision)

        self.assertEqual(
            first_result["execution_status"],
            "PendingApproval",
        )
        self.assertTrue(second_result["idempotent_replay"])
        options = first_result["tool_parameters"]["supplier_options"]
        self.assertEqual(len(options), 2)
        self.assertEqual(
            options[0]["supplier_id"],
            fixture["alternative_supplier_id"],
        )
        self.assertTrue(options[0]["recommended"])
        self.assertLess(
            options[0]["lead_time_days"],
            options[1]["lead_time_days"],
        )

        session = SessionLocal()
        try:
            created_orders = (
                session.query(PurchaseOrder)
                .filter(
                    PurchaseOrder.created_by.like(
                        "ERPilot:DemandSpike:%"
                    )
                )
                .all()
            )
            self.assertEqual(len(created_orders), 1)
            self.assertEqual(created_orders[0].quantity, 47)
            self.assertEqual(
                created_orders[0].status,
                "PendingApproval",
            )
            self.assertEqual(
                created_orders[0].supplier_id,
                fixture["alternative_supplier_id"],
            )
            self.assertEqual(session.query(ERPAction).count(), 1)
            self.assertEqual(session.query(OutboundEmail).count(), 0)
            self.assertEqual(session.query(ApprovalRequest).count(), 1)
        finally:
            session.close()

    def test_demand_spike_human_can_override_recommended_supplier(
        self,
    ) -> None:
        fixture = self._fixture()
        case = {
            "rule_type": "DemandSpike",
            "product_id": fixture["product_id"],
            "product_name": fixture["product_name"],
            "recent_sales": 55,
            "current_stock": 8,
            "lookback_hours": 48,
        }
        decision = make_erp_decision(case)
        previous_limit = settings.autonomous_po_limit

        try:
            settings.autonomous_po_limit = 100

            with contextlib.redirect_stdout(io.StringIO()):
                result = execute_tool(case, decision)
        finally:
            settings.autonomous_po_limit = previous_limit

        self.assertEqual(
            result["execution_status"],
            "PendingApproval",
        )

        session = SessionLocal()
        try:
            purchase_order = (
                session.query(PurchaseOrder)
                .filter(
                    PurchaseOrder.created_by.like(
                        "ERPilot:DemandSpike:%"
                    )
                )
                .one()
            )
            self.assertEqual(
                purchase_order.status,
                "PendingApproval",
            )
            approval = session.query(ApprovalRequest).one()
            with patch(
                "backend.services.erp_action_service.send_purchase_order_email",
                return_value={
                    "status": "Sent",
                    "recipient": "primary@example.com",
                    "subject": "Yeni Satın Alma Siparişi",
                    "message": "Satın alma siparişi tedarikçiye gönderildi.",
                },
            ):
                resolved = resolve_demand_spike_approval(
                    session,
                    approval_request_id=approval.approval_request_id,
                    choice="approve_order",
                    supplier_id=fixture["primary_supplier_id"],
                    actor="integration-test",
                )
            self.assertTrue(resolved["success"])
            self.assertEqual(purchase_order.status, "Ordered")
            self.assertEqual(
                purchase_order.supplier_id,
                fixture["primary_supplier_id"],
            )
            self.assertEqual(approval.status, "Approved")
            email = session.query(OutboundEmail).one()
            self.assertEqual(email.status, "Sent")
            self.assertEqual(email.recipient_email, "primary@example.com")
            self.assertEqual(
                resolved["tool_parameters"]["selected_supplier_id"],
                fixture["primary_supplier_id"],
            )
        finally:
            session.close()

    def test_supplier_delay_requires_human_choice_before_backup_po(
        self,
    ) -> None:
        fixture = self._fixture()
        purchase_order_id = self._source_purchase_order(
            fixture,
            order_number="PO-2026-TEST-DELAY",
        )
        old_date = utc_now() + timedelta(days=1)
        new_date = utc_now() + timedelta(days=7)
        message = EmailMessage()
        message["From"] = "primary@example.com"
        message["To"] = "procurement@example.com"
        message["Subject"] = (
            "Delivery Delay - PO-2026-12345"
        )

        session = SessionLocal()
        try:
            source = session.get(PurchaseOrder, purchase_order_id)
            alternative = session.get(
                Supplier,
                fixture["alternative_supplier_id"],
            )
            source.order_number = "PO-2026-12345"
            source.expected_delivery_date = old_date
            alternative.email = None
            session.commit()
        finally:
            session.close()

        message.set_content(
            "Purchase Order: PO-2026-12345\n"
            "Product: ERPilot Action Test Product\n"
            "Quantity: 50\n"
            f"Old Delivery Date: {old_date.date().isoformat()}\n"
            f"New Delivery Date: {new_date.date().isoformat()}\n"
            "Supplier: Primary Supplier"
        )

        with contextlib.redirect_stdout(io.StringIO()):
            processed = process_email(
                1001,
                message.as_bytes(),
            )

        self.assertTrue(processed)

        session = SessionLocal()
        try:
            source = session.get(PurchaseOrder, purchase_order_id)
            self.assertEqual(source.status, "Approved")
            self.assertEqual(
                source.expected_delivery_date.date(),
                old_date.date(),
            )
            mitigation_orders = (
                session.query(PurchaseOrder)
                .filter(
                    PurchaseOrder.created_by.like(
                        "ERPilot:SupplierDelay:%"
                    )
                )
                .all()
            )
            self.assertEqual(len(mitigation_orders), 0)
            approval = session.query(ApprovalRequest).one()
            self.assertEqual(approval.status, "Pending")
            supplier_message = session.query(SupplierMessage).one()
            self.assertEqual(
                supplier_message.processing_status,
                "PendingApproval",
            )
            action = session.query(ERPAction).one()
            action_result = json.loads(action.result_json)
            self.assertTrue(
                action_result["tool_parameters"]["source_order_unchanged"]
            )
            self.assertEqual(
                [
                    option["value"]
                    for option in action_result["tool_parameters"][
                        "decision_options"
                    ]
                ],
                [
                    "wait_for_supplier",
                    "reject_delay",
                    "order_from_alternative",
                ],
            )
            self.assertEqual(session.query(DecisionLog).count(), 1)
            self.assertEqual(session.query(AgentExecution).count(), 1)
            self.assertEqual(session.query(AgentMessage).count(), 1)
            decision_log = session.query(DecisionLog).one()
            self.assertEqual(decision_log.status, "PendingApproval")

            resolve_supplier_delay_approval(
                session,
                approval_request_id=approval.approval_request_id,
                choice="order_from_alternative",
                supplier_id=fixture["alternative_supplier_id"],
                actor="integration-test",
            )
            source = session.get(PurchaseOrder, purchase_order_id)
            self.assertEqual(source.status, "Cancelled")
            mitigation_orders = (
                session.query(PurchaseOrder)
                .filter(
                    PurchaseOrder.created_by.like(
                        "ERPilot:SupplierDelay:%"
                    )
                )
                .all()
            )
            self.assertEqual(len(mitigation_orders), 1)
            self.assertEqual(
                mitigation_orders[0].supplier_id,
                fixture["alternative_supplier_id"],
            )
            self.assertEqual(mitigation_orders[0].quantity, 50)
            self.assertEqual(mitigation_orders[0].status, "Ordered")
            self.assertEqual(session.query(OutboundEmail).count(), 0)
        finally:
            session.close()

        overview = get_operations_overview(limit=20)
        self.assertEqual(len(overview["activities"]), 1)
        activity = overview["activities"][0]
        self.assertIsNotNone(activity["mail"])
        self.assertEqual(
            activity["mail"]["purchase_order_number"],
            "PO-2026-12345",
        )
        self.assertIn(
            "ertelendi",
            activity["mail"]["summary"],
        )
        self.assertTrue(activity["sql_effects"])
        self.assertEqual(
            activity["supplier_delay_approval"]["status"],
            "ApprovedAlternative",
        )
        self.assertFalse(
            activity["supplier_delay_approval"][
                "legacy_preapproval_change"
            ]
        )
        self.assertIsNone(
            activity["supplier_delay_approval"]["outbound_email"]
        )
        self.assertEqual(
            [step["key"] for step in activity["workflow"]],
            ["mail", "inventory", "approval", "purchase_order"],
        )

    def test_unverified_delay_sender_is_sent_to_human_not_rejected(self) -> None:
        fixture = self._fixture()
        purchase_order_id = self._source_purchase_order(
            fixture,
            order_number="PO-2026-54320",
        )
        session = SessionLocal()
        try:
            source = session.get(PurchaseOrder, purchase_order_id)
            old_date = source.expected_delivery_date
        finally:
            session.close()
        new_date = old_date + timedelta(days=7)
        message = EmailMessage()
        message["From"] = "supplier-test-alias@example.com"
        message["To"] = "procurement@example.com"
        message["Subject"] = "Delivery Delay - PO-2026-54320"
        message.set_content(
            "Purchase Order: PO-2026-54320\n"
            "Product: ERPilot Action Test Product\n"
            "Quantity: 50\n"
            f"Old Delivery Date: {old_date.date().isoformat()}\n"
            f"New Delivery Date: {new_date.date().isoformat()}\n"
            "Supplier: Primary Supplier"
        )

        previous_setting = settings.allow_unverified_supplier_review
        settings.allow_unverified_supplier_review = True
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                processed = process_email(1002, message.as_bytes())
        finally:
            settings.allow_unverified_supplier_review = previous_setting

        self.assertTrue(processed)
        session = SessionLocal()
        try:
            supplier_message = session.query(SupplierMessage).one()
            self.assertEqual(supplier_message.processing_status, "PendingApproval")
            self.assertFalse(supplier_message.sender_verified)
            self.assertIn("insan", supplier_message.error_message.lower())
            self.assertEqual(session.query(ApprovalRequest).one().status, "Pending")
            source = session.get(PurchaseOrder, purchase_order_id)
            self.assertEqual(source.status, "Approved")
            self.assertEqual(source.expected_delivery_date, old_date)
        finally:
            session.close()

    def test_personal_price_email_goes_to_accept_or_reject_only(self) -> None:
        fixture = self._fixture()
        source_id = self._source_purchase_order(
            fixture,
            order_number="PO-2026-54321",
        )
        message = EmailMessage()
        message["From"] = "ekmenzeynep4@gmail.com"
        message["To"] = "procurement@example.com"
        message["Subject"] = "Price Increase - PO-2026-54321"
        message.set_content(
            "Purchase Order: PO-2026-54321\n"
            "Product: ERPilot Action Test Product\n"
            "Old Price: 1500\n"
            "New Price: 2400\n"
            "Currency: TRY\n"
            "Effective Date: 2026-08-20\n"
            "Supplier: Primary Supplier"
        )
        with contextlib.redirect_stdout(io.StringIO()):
            processed = process_email(1003, message.as_bytes())
        self.assertTrue(processed)

        session = SessionLocal()
        try:
            source = session.get(PurchaseOrder, source_id)
            self.assertEqual(source.status, "Approved")
            self.assertEqual(source.unit_cost, Decimal("1500.00"))
            approval = session.query(ApprovalRequest).one()
            self.assertEqual(approval.scenario_name, "PriceAnomaly")
            self.assertEqual(approval.status, "Pending")
            supplier_message = session.query(SupplierMessage).one()
            self.assertEqual(supplier_message.processing_status, "PendingApproval")
            self.assertFalse(supplier_message.sender_verified)

            action = session.query(ERPAction).one()
            parameters = json.loads(action.result_json)["tool_parameters"]
            self.assertEqual(
                [row["value"] for row in parameters["decision_options"]],
                ["accept_price", "reject_price"],
            )
            with self.assertRaisesRegex(ValueError, "Geçersiz Price Anomaly"):
                resolve_price_anomaly_approval(
                    session,
                    approval_request_id=approval.approval_request_id,
                    choice="order_from_alternative",
                    supplier_id=fixture["alternative_supplier_id"],
                    actor="integration-test",
                )
            result = resolve_price_anomaly_approval(
                session,
                approval_request_id=approval.approval_request_id,
                choice="reject_price",
                supplier_id=None,
                actor="integration-test",
            )
            self.assertTrue(result["success"])
            source = session.get(PurchaseOrder, source_id)
            self.assertEqual(source.status, "Approved")
            self.assertEqual(source.unit_cost, Decimal("1500.00"))
            self.assertEqual(
                session.query(PurchaseOrder)
                .filter(PurchaseOrder.created_by.like("ERPilot:PriceAnomaly:%"))
                .count(),
                0,
            )
            self.assertEqual(session.query(OutboundEmail).count(), 0)
            self.assertEqual(supplier_message.processing_status, "RejectedPrice")
        finally:
            session.close()

    def test_price_anomaly_accepts_new_price_without_email_or_new_po(self) -> None:
        fixture = self._fixture()
        source_id = self._source_purchase_order(
            fixture,
            order_number="PO-2026-54322",
        )
        case = {
            "rule_type": "PriceAnomaly",
            "purchase_order_id": source_id,
            "order_number": "PO-2026-54322",
            "product_id": fixture["product_id"],
            "product_name": fixture["product_name"],
            "supplier_id": fixture["primary_supplier_id"],
            "historical_average": 1500.0,
            "latest_unit_cost": 2400.0,
            "increase_percentage": 60.0,
            "source_reference": "SupplierMessage:77",
        }
        decision = make_erp_decision(case)
        with contextlib.redirect_stdout(io.StringIO()):
            result = execute_tool(case, decision)
        self.assertEqual(result["execution_status"], "PendingApproval")

        session = SessionLocal()
        try:
            approval = session.query(ApprovalRequest).one()
            resolved = resolve_price_anomaly_approval(
                session,
                approval_request_id=approval.approval_request_id,
                choice="accept_price",
                supplier_id=None,
                actor="integration-test",
            )
            self.assertTrue(resolved["success"])
            source = session.get(PurchaseOrder, source_id)
            self.assertEqual(source.status, "Approved")
            self.assertEqual(source.unit_cost, Decimal("2400.00"))
            self.assertEqual(source.total_amount, Decimal("120000.00"))
            self.assertEqual(approval.status, "AcceptedPrice")
            self.assertEqual(session.query(OutboundEmail).count(), 0)
            self.assertEqual(
                session.query(PurchaseOrder)
                .filter(PurchaseOrder.created_by.like("ERPilot:PriceAnomaly:%"))
                .count(),
                0,
            )
        finally:
            session.close()

    def test_supplier_delay_without_stock_risk_still_requires_approval(
        self,
    ) -> None:
        fixture = self._fixture()
        purchase_order_id = self._source_purchase_order(
            fixture,
            order_number="PO-NO-RISK-DELAY",
        )
        session = SessionLocal()
        try:
            inventory = (
                session.query(Inventory)
                .filter(Inventory.product_id == fixture["product_id"])
                .one()
            )
            inventory.quantity_on_hand = 100_000
            source = session.get(PurchaseOrder, purchase_order_id)
            old_date = utc_now() + timedelta(days=1)
            new_date = utc_now() + timedelta(days=7)
            source.expected_delivery_date = old_date
            session.commit()
        finally:
            session.close()

        result = execute_tool(
            {
                "purchase_order_id": purchase_order_id,
                "order_number": "PO-NO-RISK-DELAY",
                "product_id": fixture["product_id"],
                "product_name": fixture["product_name"],
                "rule_type": "SupplierDelay",
                "old_delivery_date": old_date.isoformat(),
                "new_delivery_date": new_date.isoformat(),
                "source_reference": "Test:NoRisk",
            },
            {
                "action": "UpdateDeliveryDateAndMitigateRisk",
                "priority": "High",
                "confidence": 0.88,
                "reason": "Confirmed supplier delay without stock risk.",
                "source": "TestFixture",
            },
        )
        self.assertEqual(result["execution_status"], "PendingApproval")
        self.assertEqual(
            result["tool_parameters"]["inventory_risk"]["shortage_quantity"],
            0,
        )

        session = SessionLocal()
        try:
            approval = session.query(ApprovalRequest).one()
            source = session.get(PurchaseOrder, purchase_order_id)
            self.assertEqual(source.status, "Approved")
            self.assertEqual(
                source.expected_delivery_date.date(),
                old_date.date(),
            )
            resolution = resolve_supplier_delay_approval(
                session,
                approval_request_id=approval.approval_request_id,
                choice="wait_for_supplier",
                supplier_id=None,
                actor="integration-test",
            )
            self.assertEqual(resolution["execution_status"], "Completed")
            self.assertEqual(approval.status, "AcceptedDelay")
            source = session.get(PurchaseOrder, purchase_order_id)
            self.assertEqual(source.status, "Delayed")
            self.assertEqual(
                source.expected_delivery_date.date(),
                new_date.date(),
            )
            self.assertEqual(
                session.query(PurchaseOrder)
                .filter(
                    PurchaseOrder.created_by.like(
                        "ERPilot:SupplierDelay:%"
                    )
                )
                .count(),
                0,
            )
        finally:
            session.close()

    def test_supplier_delay_approval_does_not_overwrite_newer_po_change(
        self,
    ) -> None:
        fixture = self._fixture()
        purchase_order_id = self._source_purchase_order(
            fixture,
            order_number="PO-STALE-APPROVAL",
        )
        session = SessionLocal()
        try:
            source = session.get(PurchaseOrder, purchase_order_id)
            old_date = source.expected_delivery_date
        finally:
            session.close()
        new_date = old_date + timedelta(days=7)

        execute_tool(
            {
                "purchase_order_id": purchase_order_id,
                "order_number": "PO-STALE-APPROVAL",
                "product_id": fixture["product_id"],
                "product_name": fixture["product_name"],
                "rule_type": "SupplierDelay",
                "old_delivery_date": old_date.isoformat(),
                "new_delivery_date": new_date.isoformat(),
                "source_reference": "Test:StaleApproval",
            },
            {
                "action": "UpdateDeliveryDateAndMitigateRisk",
                "priority": "High",
                "confidence": 0.91,
                "reason": "Confirmed delay requires human decision.",
                "source": "TestFixture",
            },
        )

        session = SessionLocal()
        try:
            source = session.get(PurchaseOrder, purchase_order_id)
            source.status = "Delivered"
            session.commit()
            approval = session.query(ApprovalRequest).one()
            with self.assertRaisesRegex(ValueError, "İşlem uygulanmadı"):
                resolve_supplier_delay_approval(
                    session,
                    approval_request_id=approval.approval_request_id,
                    choice="wait_for_supplier",
                    supplier_id=None,
                    actor="integration-test",
                )
            session.rollback()
            source = session.get(PurchaseOrder, purchase_order_id)
            self.assertEqual(source.status, "Delivered")
            self.assertEqual(
                source.expected_delivery_date.date(),
                old_date.date(),
            )
            self.assertEqual(approval.status, "Pending")
        finally:
            session.close()

    def test_supplier_delay_can_be_rejected_without_changing_source_po(
        self,
    ) -> None:
        fixture = self._fixture()
        purchase_order_id = self._source_purchase_order(
            fixture,
            order_number="PO-REJECT-DELAY",
        )
        session = SessionLocal()
        try:
            source = session.get(PurchaseOrder, purchase_order_id)
            old_date = source.expected_delivery_date
        finally:
            session.close()
        new_date = old_date + timedelta(days=7)

        result = execute_tool(
            {
                "purchase_order_id": purchase_order_id,
                "order_number": "PO-REJECT-DELAY",
                "product_id": fixture["product_id"],
                "product_name": fixture["product_name"],
                "rule_type": "SupplierDelay",
                "old_delivery_date": old_date.isoformat(),
                "new_delivery_date": new_date.isoformat(),
                "source_reference": "Test:RejectDelay",
            },
            {
                "action": "UpdateDeliveryDateAndMitigateRisk",
                "priority": "High",
                "confidence": 0.91,
                "reason": "Confirmed delay requires human decision.",
                "source": "TestFixture",
            },
        )
        self.assertEqual(result["execution_status"], "PendingApproval")

        session = SessionLocal()
        try:
            source = session.get(PurchaseOrder, purchase_order_id)
            self.assertEqual(source.status, "Approved")
            self.assertEqual(source.expected_delivery_date, old_date)
            approval = session.query(ApprovalRequest).one()
            resolution = resolve_supplier_delay_approval(
                session,
                approval_request_id=approval.approval_request_id,
                choice="reject_delay",
                supplier_id=None,
                actor="integration-test",
            )
            self.assertEqual(resolution["execution_status"], "Completed")
            self.assertEqual(approval.status, "RejectedDelay")
            source = session.get(PurchaseOrder, purchase_order_id)
            self.assertEqual(source.status, "Approved")
            self.assertEqual(source.expected_delivery_date, old_date)
            self.assertEqual(session.query(OutboundEmail).count(), 0)
            self.assertEqual(
                session.query(PurchaseOrder)
                .filter(
                    PurchaseOrder.created_by.like(
                        "ERPilot:SupplierDelay:%"
                    )
                )
                .count(),
                0,
            )
        finally:
            session.close()

    def test_reject_restores_old_v44_preapproval_po_change(self) -> None:
        fixture = self._fixture()
        purchase_order_id = self._source_purchase_order(
            fixture,
            order_number="PO-LEGACY-DELAY",
        )
        session = SessionLocal()
        try:
            source = session.get(PurchaseOrder, purchase_order_id)
            old_date = source.expected_delivery_date
        finally:
            session.close()
        new_date = old_date + timedelta(days=7)

        execute_tool(
            {
                "purchase_order_id": purchase_order_id,
                "order_number": "PO-LEGACY-DELAY",
                "product_id": fixture["product_id"],
                "product_name": fixture["product_name"],
                "rule_type": "SupplierDelay",
                "old_delivery_date": old_date.isoformat(),
                "new_delivery_date": new_date.isoformat(),
                "source_reference": "Test:LegacyDelay",
            },
            {
                "action": "UpdateDeliveryDateAndMitigateRisk",
                "priority": "High",
                "confidence": 0.91,
                "reason": "Legacy v4.4 pending delay.",
                "source": "TestFixture",
            },
        )

        session = SessionLocal()
        try:
            source = session.get(PurchaseOrder, purchase_order_id)
            source.status = "Delayed"
            source.expected_delivery_date = new_date
            action = session.query(ERPAction).one()
            stored_result = json.loads(action.result_json)
            parameters = stored_result["tool_parameters"]
            parameters.pop("source_order_unchanged")
            parameters["delivery_date_updated"] = True
            parameters["new_status"] = "Delayed"
            action.result_json = json.dumps(
                stored_result,
                ensure_ascii=False,
                default=str,
                sort_keys=True,
            )
            approval = session.query(ApprovalRequest).one()
            session.commit()

            resolution = resolve_supplier_delay_approval(
                session,
                approval_request_id=approval.approval_request_id,
                choice="reject_delay",
                supplier_id=None,
                actor="integration-test",
            )
            source = session.get(PurchaseOrder, purchase_order_id)
            self.assertEqual(source.status, "Approved")
            self.assertEqual(
                source.expected_delivery_date.date(),
                old_date.date(),
            )
            self.assertTrue(
                resolution["tool_parameters"][
                    "legacy_preapproval_change_reverted"
                ]
            )
        finally:
            session.close()

    def test_price_anomaly_places_po_on_hold_without_changing_price(
        self,
    ) -> None:
        fixture = self._fixture()
        purchase_order_id = self._source_purchase_order(
            fixture,
            order_number="PO-2026-PRICE-HOLD",
        )
        case = {
            "rule_type": "PriceAnomaly",
            "purchase_order_id": purchase_order_id,
            "order_number": "PO-2026-PRICE-HOLD",
            "product_id": fixture["product_id"],
            "product_name": fixture["product_name"],
            "supplier_id": fixture["primary_supplier_id"],
            "historical_average": 1000.0,
            "latest_unit_cost": 1800.0,
            "increase_percentage": 80.0,
        }
        with contextlib.redirect_stdout(io.StringIO()):
            process_cases([case])

        session = SessionLocal()
        try:
            purchase_order = session.get(
                PurchaseOrder,
                purchase_order_id,
            )
            self.assertEqual(purchase_order.status, "OnHold")
            self.assertEqual(
                purchase_order.unit_cost,
                Decimal("1500.00"),
            )
            log = session.query(DecisionLog).one()
            execution = session.query(AgentExecution).one()
            self.assertEqual(log.status, "PendingApproval")
            self.assertEqual(
                execution.execution_status,
                "PendingApproval",
            )
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
