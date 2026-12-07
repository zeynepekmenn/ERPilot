from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from backend.database.database import engine
from backend.models.product import Product
from backend.models.purchase_order import PurchaseOrder
from backend.models.supplier import Supplier
from backend.services.data_origin_service import (
    exclude_legacy_demo_purchase_orders,
)

ACTIVE_STATUSES = (
    "Approved",
    "Ordered",
    "Shipped",
    "PartiallyDelivered",
    "Delayed",
)
MIN_DELAY_DAYS = 1


def _severity_for_delay(delay_days: int) -> str:
    if delay_days >= 10:
        return "Critical"

    if delay_days >= 5:
        return "High"

    return "Medium"


def check_supplier_delay() -> list[dict]:
    session = Session(engine)
    delayed_cases: list[dict] = []

    try:
        current_time = datetime.now(UTC).replace(tzinfo=None)
        overdue_cutoff = current_time - timedelta(days=MIN_DELAY_DAYS)

        delayed_query = (
            session.query(
                PurchaseOrder.purchase_order_id,
                PurchaseOrder.order_number,
                PurchaseOrder.product_id,
                Product.product_name,
                PurchaseOrder.supplier_id,
                Supplier.supplier_name,
                Supplier.email.label("supplier_email"),
                PurchaseOrder.quantity,
                PurchaseOrder.status,
                PurchaseOrder.order_date,
                PurchaseOrder.expected_delivery_date,
            )
            .join(
                Product,
                Product.product_id == PurchaseOrder.product_id,
            )
            .join(
                Supplier,
                Supplier.supplier_id == PurchaseOrder.supplier_id,
            )
            .filter(
                PurchaseOrder.status.in_(ACTIVE_STATUSES),
                PurchaseOrder.expected_delivery_date.is_not(None),
                PurchaseOrder.expected_delivery_date <= overdue_cutoff,
            )
        )
        delayed_orders = (
            exclude_legacy_demo_purchase_orders(delayed_query)
            .order_by(
                PurchaseOrder.expected_delivery_date.asc(),
                PurchaseOrder.purchase_order_id.asc(),
            )
            .all()
        )

        print("=" * 60)
        print("SUPPLIER DELAY RULE RESULTS")
        print("=" * 60)

        if not delayed_orders:
            print("No supplier delay detected.")
            return delayed_cases

        for order in delayed_orders:
            delay_days = max(
                (current_time - order.expected_delivery_date).days,
                MIN_DELAY_DAYS,
            )
            severity = _severity_for_delay(delay_days)

            case = {
                "rule_type": "SupplierDelay",
                "severity": severity,
                "purchase_order_id": order.purchase_order_id,
                "order_number": order.order_number,
                "product_id": order.product_id,
                "product_name": order.product_name,
                "supplier_id": order.supplier_id,
                "supplier_name": order.supplier_name,
                "supplier_email": order.supplier_email,
                "quantity": order.quantity,
                "status": order.status,
                "order_date": order.order_date,
                "expected_delivery_date": (
                    order.expected_delivery_date
                ),
                "delay_days": delay_days,
                "observed_at": current_time,
                "source_reference": order.order_number,
                "reason": (
                    f"Purchase order {order.order_number} from "
                    f"{order.supplier_name} for {order.product_name} "
                    f"is delayed by {delay_days} day(s)."
                ),
            }

            delayed_cases.append(case)

            print(f"Purchase Order ID: {order.purchase_order_id}")
            print(f"Order Number: {order.order_number}")
            print(f"Product: {order.product_name}")
            print(f"Supplier: {order.supplier_name}")
            print(f"Quantity: {order.quantity}")
            print(f"Status: {order.status}")
            print(
                "Expected Delivery Date: "
                f"{order.expected_delivery_date}"
            )
            print(f"Delay: {delay_days} day(s)")
            print(f"Rule Status: {severity.upper()}")
            print("-" * 60)

        return delayed_cases

    except Exception as exc:
        print(f"Supplier delay rule error: {exc}")
        raise

    finally:
        session.close()


if __name__ == "__main__":
    cases = check_supplier_delay()
    print(f"\nReturned delayed cases: {len(cases)}")
