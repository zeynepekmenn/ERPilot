"""Production bootstrap.

This module intentionally creates no suppliers, products, inventory, sales,
purchase orders, price proposals, or scenario fixtures. Operational data must
arrive through the authenticated API, the supplier mailbox, or an approved
integration.
"""

from backend.database.create_tables import create_tables
from backend.database.database import SessionLocal
from backend.models.customer import Customer
from backend.models.inventory import Inventory
from backend.models.product import Product
from backend.models.purchase_order import PurchaseOrder
from backend.models.sales_order import SalesOrder
from backend.models.supplier import Supplier
from backend.models.warehouse import Warehouse
from backend.services.data_origin_service import (
    LEGACY_DEMO_PURCHASE_ORDERS,
    LEGACY_DEMO_SALES_ORDERS,
)


def seed_database() -> None:
    """Create missing tables and report current real-data readiness."""

    print("=" * 60)
    print("ERPILOT PRODUCTION BOOTSTRAP")
    print("=" * 60)
    create_tables()

    db = SessionLocal()
    try:
        counts = {
            "Suppliers": db.query(Supplier).count(),
            "Customers": db.query(Customer).count(),
            "Warehouses": db.query(Warehouse).count(),
            "Products": db.query(Product).count(),
            "Inventory": db.query(Inventory).count(),
            "SalesOrders": db.query(SalesOrder).count(),
            "PurchaseOrders": db.query(PurchaseOrder).count(),
        }
        for table_name, count in counts.items():
            print(f"{table_name}: {count}")

        legacy_sales = (
            db.query(SalesOrder.order_number)
            .filter(
                SalesOrder.order_number.in_(
                    LEGACY_DEMO_SALES_ORDERS
                )
            )
            .all()
        )
        legacy_purchase_orders = (
            db.query(PurchaseOrder.order_number)
            .filter(
                PurchaseOrder.order_number.in_(
                    LEGACY_DEMO_PURCHASE_ORDERS
                )
            )
            .all()
        )
        if legacy_sales or legacy_purchase_orders:
            print("-" * 60)
            print(
                "UYARI: Önceki sürümden demo işlem kayıtları bulundu."
            )
            print(
                "INCLUDE_LEGACY_DEMO_DATA=false olduğu sürece kurallar "
                "bu kayıtları gerçek veri hesabına katmaz."
            )
            if legacy_sales:
                print(
                    "Demo satışlar: "
                    + ", ".join(row[0] for row in legacy_sales)
                )
            if legacy_purchase_orders:
                print(
                    "Demo satın alma siparişleri: "
                    + ", ".join(
                        row[0] for row in legacy_purchase_orders
                    )
                )
    finally:
        db.close()

    print("-" * 60)
    print("Sahte işlem veya senaryo verisi oluşturulmadı.")
    print(
        "Gerçek verileri /master-data, /inventory, /sales-orders, "
        "/purchase-orders ve /supplier-events uçlarından gir."
    )
    print("=" * 60)
    print("Bootstrap başarıyla tamamlandı.")
    print("=" * 60)


if __name__ == "__main__":
    seed_database()
