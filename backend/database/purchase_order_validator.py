from sqlalchemy.orm import Session

from backend.database.database import engine
from backend.models.product import Product
from backend.models.purchase_order import PurchaseOrder
from backend.models.supplier import Supplier
from backend.services.data_origin_service import (
    exclude_legacy_demo_purchase_orders,
)


def purchase_order_exists(order_number: str) -> bool:
    """
    Purchase Order'ın ERP veritabanında bulunup bulunmadığını kontrol eder.
    """
    return get_purchase_order_context(order_number) is not None


def get_purchase_order_context(
    order_number: str,
) -> dict | None:
    """
    Onaylanan sipariş numarasını ERP kayıtlarıyla zenginleştirir.

    E-postadaki ürün ve tedarikçi metni yerine ERP verisini kaynak
    kabul ederek yanlış kayda aksiyon alınmasını önler.
    """

    session = Session(engine)

    try:
        query = (
            session.query(
                PurchaseOrder.purchase_order_id,
                PurchaseOrder.order_number,
                PurchaseOrder.product_id,
                Product.product_name,
                PurchaseOrder.supplier_id,
                Supplier.supplier_name,
                Supplier.email.label("supplier_email"),
                Supplier.lead_time_days,
                PurchaseOrder.quantity,
                PurchaseOrder.unit_cost,
                PurchaseOrder.status,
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
            .filter(PurchaseOrder.order_number == order_number)
        )
        row = exclude_legacy_demo_purchase_orders(query).first()

        if row is None:
            return None

        return {
            "purchase_order_id": row.purchase_order_id,
            "order_number": row.order_number,
            "product_id": row.product_id,
            "product_name": row.product_name,
            "supplier_id": row.supplier_id,
            "supplier_name": row.supplier_name,
            "supplier_email": row.supplier_email,
            "supplier_lead_time_days": row.lead_time_days,
            "quantity": row.quantity,
            "unit_cost": float(row.unit_cost),
            "status": row.status,
            "expected_delivery_date": row.expected_delivery_date,
        }

    finally:
        session.close()


def print_validation_result(
    order_number: str,
    exists: bool,
) -> None:
    """
    Doğrulama sonucunu terminale yazdırır.
    """

    print("\n" + "=" * 60)
    print("PURCHASE ORDER VALIDATION")
    print("=" * 60)
    print(f"Purchase Order : {order_number}")
    print(f"Exists         : {exists}")
    print("=" * 60)
