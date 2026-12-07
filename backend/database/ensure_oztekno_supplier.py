"""Idempotently ensure Öztekno Bilişim and its product offer exist."""

import argparse
import os
from decimal import Decimal

from backend.database.create_tables import create_tables
from backend.database.database import SessionLocal
from backend.models.product import Product
from backend.models.product_supplier import ProductSupplier
from backend.models.supplier import Supplier


def ensure_oztekno_supplier(
    *,
    email: str | None,
    product_name: str,
    unit_cost: Decimal,
    lead_time_days: int,
) -> tuple[Supplier, ProductSupplier]:
    create_tables()
    db = SessionLocal()
    try:
        supplier = (
            db.query(Supplier)
            .filter(Supplier.supplier_name == "Öztekno Bilişim")
            .first()
        )
        if supplier is None:
            if not email:
                raise ValueError(
                    "Öztekno Bilişim SQL'de yok. Gerçek tedarikçi e-postasını "
                    "--email ile verin veya OZTEKNO_SUPPLIER_EMAIL ayarlayın."
                )
            supplier = Supplier(
                supplier_name="Öztekno Bilişim",
                contact_name="Satın Alma",
                email=email.strip().lower(),
                lead_time_days=max(int(lead_time_days), 0),
                is_active=True,
            )
            db.add(supplier)
            db.flush()
        else:
            supplier.is_active = True
            supplier.lead_time_days = max(int(lead_time_days), 0)
            if email:
                supplier.email = email.strip().lower()

        product = (
            db.query(Product)
            .filter(Product.product_name == product_name)
            .first()
        )
        if product is None:
            raise ValueError(
                f"Ürün bulunamadı: {product_name}. Önce gerçek ürün kaydını oluşturun."
            )

        offer = (
            db.query(ProductSupplier)
            .filter(
                ProductSupplier.product_id == product.product_id,
                ProductSupplier.supplier_id == supplier.supplier_id,
            )
            .first()
        )
        if offer is None:
            offer = ProductSupplier(
                product_id=product.product_id,
                supplier_id=supplier.supplier_id,
            )
            db.add(offer)
        offer.unit_cost = unit_cost
        offer.lead_time_days = max(int(lead_time_days), 0)
        offer.minimum_order_quantity = 1
        offer.is_approved = True
        offer.is_preferred = False
        db.commit()
        db.refresh(supplier)
        db.refresh(offer)
        return supplier, offer
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--email",
        default=os.getenv("OZTEKNO_SUPPLIER_EMAIL"),
    )
    parser.add_argument(
        "--product-name",
        default="ERPilot Email Delay Test Product",
    )
    parser.add_argument("--unit-cost", type=Decimal, default=Decimal("1050.00"))
    parser.add_argument("--lead-time-days", type=int, default=2)
    args = parser.parse_args()
    supplier, offer = ensure_oztekno_supplier(
        email=args.email,
        product_name=args.product_name,
        unit_cost=args.unit_cost,
        lead_time_days=args.lead_time_days,
    )
    print("ÖZTEKNO BİLİŞİM HAZIR")
    print(f"SupplierID: {supplier.supplier_id}")
    print(f"ProductSupplierID: {offer.product_supplier_id}")
    print("Aktif: Evet | Onaylı ürün tedarikçisi: Evet")


if __name__ == "__main__":
    main()
