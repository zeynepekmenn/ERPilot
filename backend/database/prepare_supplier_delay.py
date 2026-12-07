"""Prepare live SQL master data for a Supplier Delay decision.

The command never creates a fake purchase order, inventory balance, or sale.
It validates the requested live PO and only ensures the source/alternative
supplier offers needed by the decision engine.
"""

import argparse
import os
from decimal import Decimal, ROUND_HALF_UP

from backend.database.create_tables import create_tables
from backend.database.database import SessionLocal
from backend.models.inventory import Inventory
from backend.models.product import Product
from backend.models.product_supplier import ProductSupplier
from backend.models.purchase_order import PurchaseOrder
from backend.models.supplier import Supplier


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _ensure_offer(
    db,
    *,
    product_id: int,
    supplier_id: int,
    unit_cost: Decimal,
    lead_time_days: int,
    preferred: bool,
) -> ProductSupplier:
    offer = (
        db.query(ProductSupplier)
        .filter(
            ProductSupplier.product_id == product_id,
            ProductSupplier.supplier_id == supplier_id,
        )
        .first()
    )
    if offer is None:
        offer = ProductSupplier(
            product_id=product_id,
            supplier_id=supplier_id,
        )
        db.add(offer)
    offer.unit_cost = _money(unit_cost)
    offer.lead_time_days = max(int(lead_time_days), 0)
    offer.minimum_order_quantity = 1
    offer.is_approved = True
    offer.is_preferred = preferred
    return offer


def prepare_supplier_delay(
    *,
    order_number: str,
    alternative_supplier_name: str,
    alternative_email: str | None,
    alternative_unit_cost: Decimal | None,
    alternative_lead_time_days: int,
    source_supplier_email: str | None,
) -> dict:
    create_tables()
    db = SessionLocal()
    try:
        row = (
            db.query(PurchaseOrder, Product, Supplier)
            .join(Product, Product.product_id == PurchaseOrder.product_id)
            .join(Supplier, Supplier.supplier_id == PurchaseOrder.supplier_id)
            .filter(PurchaseOrder.order_number == order_number.strip().upper())
            .first()
        )
        if row is None:
            raise ValueError(
                f"Canlı SQL'de {order_number} bulunamadı. Sahte PO oluşturulmadı."
            )
        purchase_order, product, source_supplier = row
        if source_supplier_email:
            source_supplier.email = source_supplier_email.strip().lower()

        _ensure_offer(
            db,
            product_id=product.product_id,
            supplier_id=source_supplier.supplier_id,
            unit_cost=Decimal(str(purchase_order.unit_cost)),
            lead_time_days=source_supplier.lead_time_days,
            preferred=True,
        )

        alternative = (
            db.query(Supplier)
            .filter(Supplier.supplier_name == alternative_supplier_name.strip())
            .first()
        )
        if alternative is None:
            alternative = Supplier(
                supplier_name=alternative_supplier_name.strip(),
                contact_name="Satın Alma",
                email=(
                    alternative_email.strip().lower()
                    if alternative_email
                    else None
                ),
                lead_time_days=max(int(alternative_lead_time_days), 0),
                is_active=True,
            )
            db.add(alternative)
            db.flush()
        else:
            alternative.is_active = True
            alternative.lead_time_days = max(int(alternative_lead_time_days), 0)
            if alternative_email:
                alternative.email = alternative_email.strip().lower()
        if alternative.supplier_id == source_supplier.supplier_id:
            raise ValueError("Alternatif tedarikçi kaynak tedarikçiyle aynı olamaz.")

        unit_cost = alternative_unit_cost or _money(
            Decimal(str(purchase_order.unit_cost)) * Decimal("1.05")
        )
        offer = _ensure_offer(
            db,
            product_id=product.product_id,
            supplier_id=alternative.supplier_id,
            unit_cost=unit_cost,
            lead_time_days=alternative.lead_time_days,
            preferred=False,
        )
        inventory_rows = (
            db.query(Inventory)
            .filter(Inventory.product_id == product.product_id)
            .all()
        )
        available = sum(
            max(int(item.quantity_on_hand) - int(item.reserved_quantity), 0)
            for item in inventory_rows
        )
        db.commit()
        return {
            "order_number": purchase_order.order_number,
            "product": product.product_name,
            "source_supplier": source_supplier.supplier_name,
            "source_email_ready": bool(str(source_supplier.email or "").strip()),
            "alternative_supplier": alternative.supplier_name,
            "alternative_email_ready": bool(str(alternative.email or "").strip()),
            "alternative_offer_id": offer.product_supplier_id,
            "alternative_unit_cost": float(offer.unit_cost),
            "alternative_lead_time_days": offer.lead_time_days,
            "available_inventory": available,
            "inventory_row_count": len(inventory_rows),
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--order-number", default="PO-2026-99201")
    parser.add_argument("--alternative-supplier-name", default="Öztekno Bilişim")
    parser.add_argument(
        "--alternative-email",
        default=os.getenv("OZTEKNO_SUPPLIER_EMAIL"),
    )
    parser.add_argument("--alternative-unit-cost", type=Decimal)
    parser.add_argument("--alternative-lead-time-days", type=int, default=2)
    parser.add_argument("--source-supplier-email")
    args = parser.parse_args()
    result = prepare_supplier_delay(
        order_number=args.order_number,
        alternative_supplier_name=args.alternative_supplier_name,
        alternative_email=args.alternative_email,
        alternative_unit_cost=args.alternative_unit_cost,
        alternative_lead_time_days=args.alternative_lead_time_days,
        source_supplier_email=args.source_supplier_email,
    )
    print("SUPPLIER DELAY CANLI SQL AKIŞI HAZIR")
    for key, value in result.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
