from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.api.dependencies import require_operations_api_key
from backend.database.database import SessionLocal
from backend.models.customer import Customer
from backend.models.product import Product
from backend.models.product_supplier import ProductSupplier
from backend.models.supplier import Supplier
from backend.models.warehouse import Warehouse
from backend.services.api_event_service import (
    finish_api_event,
    start_api_event,
)
from backend.services.audit_service import new_correlation_id
from backend.services.operations_service import (
    create_customer,
    create_product,
    create_supplier,
    create_warehouse,
    upsert_product_supplier,
)

router = APIRouter(
    prefix="/master-data",
    tags=["Real Master Data"],
)


class WriteContext(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=160)
    actor: str = Field(min_length=2, max_length=150)
    source: str = Field(default="OperationsAPI", max_length=80)


class SupplierCreate(WriteContext):
    supplier_name: str = Field(min_length=2, max_length=150)
    contact_name: str | None = Field(default=None, max_length=120)
    email: str = Field(min_length=3, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    lead_time_days: int = Field(default=7, ge=0, le=365)


class CustomerCreate(WriteContext):
    customer_name: str = Field(min_length=2, max_length=150)
    customer_type: str = Field(default="Individual", max_length=50)
    email: str | None = Field(default=None, max_length=150)
    phone: str | None = Field(default=None, max_length=30)
    city: str | None = Field(default=None, max_length=100)
    country: str = Field(default="Türkiye", max_length=100)


class WarehouseCreate(WriteContext):
    warehouse_name: str = Field(min_length=2, max_length=150)
    city: str = Field(min_length=2, max_length=100)
    country: str = Field(default="Türkiye", max_length=100)


class ProductCreate(WriteContext):
    supplier_id: int = Field(gt=0)
    sku: str = Field(min_length=2, max_length=50)
    product_name: str = Field(min_length=2, max_length=150)
    category: str = Field(min_length=2, max_length=100)
    unit_price: Decimal = Field(gt=0)
    reorder_level: int = Field(default=10, ge=0)


class ProductBulkRow(BaseModel):
    supplier_id: int = Field(gt=0)
    sku: str = Field(min_length=2, max_length=50)
    product_name: str = Field(min_length=2, max_length=150)
    category: str = Field(min_length=2, max_length=100)
    unit_price: Decimal = Field(gt=0)
    reorder_level: int = Field(default=10, ge=0)


class ProductBulkCreate(WriteContext):
    products: list[ProductBulkRow] = Field(
        min_length=1,
        max_length=2000,
    )


class ProductSupplierUpsert(WriteContext):
    product_id: int = Field(gt=0)
    supplier_id: int = Field(gt=0)
    unit_cost: Decimal = Field(gt=0)
    lead_time_days: int | None = Field(default=None, ge=0, le=365)
    minimum_order_quantity: int = Field(default=1, ge=1)
    is_preferred: bool = False


def _replay(inbound_event_id: int, status: str) -> dict:
    return {
        "success": True,
        "idempotent_replay": True,
        "inbound_event_id": inbound_event_id,
        "event_status": status,
        "message": "This input event was already received.",
    }


@router.post("/suppliers", dependencies=[Depends(require_operations_api_key)])
def add_supplier(payload: SupplierCreate) -> dict:
    data = payload.model_dump(mode="json")
    event_id, replay, event_status = start_api_event(
        idempotency_key=payload.idempotency_key,
        event_type="SupplierCreateRequested",
        source_reference=payload.email,
        payload=data,
    )
    if replay:
        return _replay(event_id, event_status)
    db = SessionLocal()
    try:
        supplier = create_supplier(
            db,
            supplier_name=payload.supplier_name,
            contact_name=payload.contact_name,
            email=payload.email,
            phone=payload.phone,
            lead_time_days=payload.lead_time_days,
            actor=payload.actor,
            source=payload.source,
            correlation_id=new_correlation_id(),
        )
        db.commit()
        finish_api_event(event_id, status="Processed")
        return {
            "success": True,
            "inbound_event_id": event_id,
            "supplier_id": supplier.supplier_id,
        }
    except ValueError as exc:
        db.rollback()
        finish_api_event(event_id, status="Failed", error_message=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        db.close()


@router.post("/customers", dependencies=[Depends(require_operations_api_key)])
def add_customer(payload: CustomerCreate) -> dict:
    data = payload.model_dump(mode="json")
    event_id, replay, event_status = start_api_event(
        idempotency_key=payload.idempotency_key,
        event_type="CustomerCreateRequested",
        source_reference=payload.email or payload.customer_name,
        payload=data,
    )
    if replay:
        return _replay(event_id, event_status)
    db = SessionLocal()
    try:
        customer = create_customer(
            db,
            customer_name=payload.customer_name,
            customer_type=payload.customer_type,
            email=payload.email,
            phone=payload.phone,
            city=payload.city,
            country=payload.country,
            actor=payload.actor,
            source=payload.source,
            correlation_id=new_correlation_id(),
        )
        db.commit()
        finish_api_event(event_id, status="Processed")
        return {
            "success": True,
            "inbound_event_id": event_id,
            "customer_id": customer.customer_id,
        }
    except ValueError as exc:
        db.rollback()
        finish_api_event(event_id, status="Failed", error_message=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        db.close()


@router.post("/warehouses", dependencies=[Depends(require_operations_api_key)])
def add_warehouse(payload: WarehouseCreate) -> dict:
    data = payload.model_dump(mode="json")
    event_id, replay, event_status = start_api_event(
        idempotency_key=payload.idempotency_key,
        event_type="WarehouseCreateRequested",
        source_reference=payload.warehouse_name,
        payload=data,
    )
    if replay:
        return _replay(event_id, event_status)
    db = SessionLocal()
    try:
        warehouse = create_warehouse(
            db,
            warehouse_name=payload.warehouse_name,
            city=payload.city,
            country=payload.country,
            actor=payload.actor,
            source=payload.source,
            correlation_id=new_correlation_id(),
        )
        db.commit()
        finish_api_event(event_id, status="Processed")
        return {
            "success": True,
            "inbound_event_id": event_id,
            "warehouse_id": warehouse.warehouse_id,
        }
    except ValueError as exc:
        db.rollback()
        finish_api_event(event_id, status="Failed", error_message=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        db.close()


@router.post("/products", dependencies=[Depends(require_operations_api_key)])
def add_product(payload: ProductCreate) -> dict:
    data = payload.model_dump(mode="json")
    event_id, replay, event_status = start_api_event(
        idempotency_key=payload.idempotency_key,
        event_type="ProductCreateRequested",
        source_reference=payload.sku,
        payload=data,
    )
    if replay:
        return _replay(event_id, event_status)
    db = SessionLocal()
    try:
        product = create_product(
            db,
            supplier_id=payload.supplier_id,
            sku=payload.sku,
            product_name=payload.product_name,
            category=payload.category,
            unit_price=payload.unit_price,
            reorder_level=payload.reorder_level,
            actor=payload.actor,
            source=payload.source,
            correlation_id=new_correlation_id(),
        )
        db.commit()
        finish_api_event(event_id, status="Processed")
        return {
            "success": True,
            "inbound_event_id": event_id,
            "product_id": product.product_id,
        }
    except ValueError as exc:
        db.rollback()
        finish_api_event(event_id, status="Failed", error_message=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        db.close()


@router.post(
    "/products/bulk",
    dependencies=[Depends(require_operations_api_key)],
)
def add_products_bulk(payload: ProductBulkCreate) -> dict:
    data = payload.model_dump(mode="json")
    event_id, replay, event_status = start_api_event(
        idempotency_key=payload.idempotency_key,
        event_type="ProductBulkImportRequested",
        source_reference=f"{len(payload.products)} products",
        payload=data,
    )
    if replay:
        return _replay(event_id, event_status)

    db = SessionLocal()
    correlation_id = new_correlation_id()
    try:
        products = [
            create_product(
                db,
                supplier_id=row.supplier_id,
                sku=row.sku,
                product_name=row.product_name,
                category=row.category,
                unit_price=row.unit_price,
                reorder_level=row.reorder_level,
                actor=payload.actor,
                source=payload.source,
                correlation_id=correlation_id,
            )
            for row in payload.products
        ]
        db.commit()
        finish_api_event(event_id, status="Processed")
        return {
            "success": True,
            "inbound_event_id": event_id,
            "correlation_id": correlation_id,
            "created_count": len(products),
            "product_ids": [row.product_id for row in products],
        }
    except ValueError as exc:
        db.rollback()
        finish_api_event(event_id, status="Failed", error_message=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        db.close()


@router.post(
    "/product-suppliers",
    dependencies=[Depends(require_operations_api_key)],
)
def put_product_supplier(payload: ProductSupplierUpsert) -> dict:
    data = payload.model_dump(mode="json")
    event_id, replay, event_status = start_api_event(
        idempotency_key=payload.idempotency_key,
        event_type="ProductSupplierOfferRequested",
        source_reference=(
            f"{payload.product_id}:{payload.supplier_id}"
        ),
        payload=data,
    )
    if replay:
        return _replay(event_id, event_status)
    db = SessionLocal()
    try:
        offer = upsert_product_supplier(
            db,
            product_id=payload.product_id,
            supplier_id=payload.supplier_id,
            unit_cost=payload.unit_cost,
            lead_time_days=payload.lead_time_days,
            minimum_order_quantity=payload.minimum_order_quantity,
            is_preferred=payload.is_preferred,
            actor=payload.actor,
            source=payload.source,
            correlation_id=new_correlation_id(),
        )
        db.commit()
        finish_api_event(event_id, status="Processed")
        return {
            "success": True,
            "inbound_event_id": event_id,
            "product_supplier_id": offer.product_supplier_id,
        }
    except ValueError as exc:
        db.rollback()
        finish_api_event(event_id, status="Failed", error_message=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        db.close()


@router.get("")
def get_master_data() -> dict:
    db = SessionLocal()
    try:
        return {
            "success": True,
            "suppliers": [
                {
                    "supplier_id": row.supplier_id,
                    "supplier_name": row.supplier_name,
                    "email": row.email,
                    "lead_time_days": row.lead_time_days,
                    "is_active": row.is_active,
                }
                for row in db.query(Supplier)
                .order_by(Supplier.supplier_id)
                .all()
            ],
            "customers": [
                {
                    "customer_id": row.customer_id,
                    "customer_name": row.customer_name,
                    "email": row.email,
                    "is_active": row.is_active,
                }
                for row in db.query(Customer)
                .order_by(Customer.customer_id)
                .all()
            ],
            "warehouses": [
                {
                    "warehouse_id": row.warehouse_id,
                    "warehouse_name": row.warehouse_name,
                    "city": row.city,
                    "is_active": row.is_active,
                }
                for row in db.query(Warehouse)
                .order_by(Warehouse.warehouse_id)
                .all()
            ],
            "products": [
                {
                    "product_id": row.product_id,
                    "supplier_id": row.supplier_id,
                    "sku": row.sku,
                    "product_name": row.product_name,
                    "category": row.category,
                    "unit_price": float(row.unit_price),
                    "reorder_level": row.reorder_level,
                    "is_active": row.is_active,
                }
                for row in db.query(Product)
                .order_by(Product.product_id)
                .all()
            ],
            "product_suppliers": [
                {
                    "product_supplier_id": row.product_supplier_id,
                    "product_id": row.product_id,
                    "supplier_id": row.supplier_id,
                    "unit_cost": float(row.unit_cost),
                    "lead_time_days": row.lead_time_days,
                    "minimum_order_quantity": (
                        row.minimum_order_quantity
                    ),
                    "is_approved": row.is_approved,
                    "is_preferred": row.is_preferred,
                }
                for row in db.query(ProductSupplier)
                .order_by(ProductSupplier.product_supplier_id)
                .all()
            ],
        }
    finally:
        db.close()
