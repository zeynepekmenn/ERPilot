from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.api.dependencies import require_operations_api_key
from backend.database.database import SessionLocal
from backend.models.product import Product
from backend.models.purchase_order import PurchaseOrder
from backend.models.supplier import Supplier
from backend.services.api_event_service import (
    finish_api_event,
    start_api_event,
)
from backend.services.audit_service import new_correlation_id
from backend.services.data_origin_service import (
    exclude_legacy_demo_purchase_orders,
)
from backend.services.operations_service import create_purchase_order

router = APIRouter(
    prefix="/purchase-orders",
    tags=["Purchase Orders"],
)


class PurchaseOrderCreate(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=160)
    order_number: str = Field(min_length=3, max_length=50)
    product_id: int = Field(gt=0)
    supplier_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    unit_cost: Decimal = Field(gt=0)
    status: str = Field(default="Approved", max_length=50)
    order_date: datetime | None = None
    expected_delivery_date: datetime | None = None
    actor: str = Field(min_length=2, max_length=150)
    source: str = Field(default="OperationsAPI", max_length=80)


class PurchaseOrderBulkRow(BaseModel):
    order_number: str = Field(min_length=3, max_length=50)
    product_id: int = Field(gt=0)
    supplier_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    unit_cost: Decimal = Field(gt=0)
    status: str = Field(default="Approved", max_length=50)
    order_date: datetime | None = None
    expected_delivery_date: datetime | None = None


class PurchaseOrderBulkCreate(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=160)
    actor: str = Field(min_length=2, max_length=150)
    source: str = Field(default="OperationsAPI", max_length=80)
    purchase_orders: list[PurchaseOrderBulkRow] = Field(
        min_length=1,
        max_length=2000,
    )


@router.post("", dependencies=[Depends(require_operations_api_key)])
def add_purchase_order(payload: PurchaseOrderCreate) -> dict:
    data = payload.model_dump(mode="json")
    event_id, replay, event_status = start_api_event(
        idempotency_key=payload.idempotency_key,
        event_type="PurchaseOrderReceived",
        source_reference=payload.order_number,
        payload=data,
    )
    if replay:
        return {
            "success": True,
            "idempotent_replay": True,
            "inbound_event_id": event_id,
            "event_status": event_status,
        }
    session = SessionLocal()
    try:
        purchase_order, order_replay = create_purchase_order(
            session,
            order_number=payload.order_number,
            product_id=payload.product_id,
            supplier_id=payload.supplier_id,
            quantity=payload.quantity,
            unit_cost=payload.unit_cost,
            status=payload.status,
            order_date=payload.order_date,
            expected_delivery_date=payload.expected_delivery_date,
            actor=payload.actor,
            source=payload.source,
            correlation_id=new_correlation_id(),
        )
        session.commit()
        finish_api_event(event_id, status="Processed")
        return {
            "success": True,
            "inbound_event_id": event_id,
            "purchase_order_id": (
                purchase_order.purchase_order_id
            ),
            "order_number": purchase_order.order_number,
            "status": purchase_order.status,
            "idempotent_order_replay": order_replay,
        }
    except ValueError as exc:
        session.rollback()
        finish_api_event(event_id, status="Failed", error_message=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        session.close()


@router.post(
    "/bulk",
    dependencies=[Depends(require_operations_api_key)],
)
def add_purchase_orders_bulk(payload: PurchaseOrderBulkCreate) -> dict:
    data = payload.model_dump(mode="json")
    event_id, replay, event_status = start_api_event(
        idempotency_key=payload.idempotency_key,
        event_type="PurchaseOrderBulkImportRequested",
        source_reference=f"{len(payload.purchase_orders)} purchase orders",
        payload=data,
    )
    if replay:
        return {
            "success": True,
            "idempotent_replay": True,
            "inbound_event_id": event_id,
            "event_status": event_status,
        }

    session = SessionLocal()
    correlation_id = new_correlation_id()
    try:
        purchase_orders = [
            create_purchase_order(
                session,
                order_number=row.order_number,
                product_id=row.product_id,
                supplier_id=row.supplier_id,
                quantity=row.quantity,
                unit_cost=row.unit_cost,
                status=row.status,
                order_date=row.order_date,
                expected_delivery_date=row.expected_delivery_date,
                actor=payload.actor,
                source=payload.source,
                correlation_id=correlation_id,
            )[0]
            for row in payload.purchase_orders
        ]
        session.commit()
        finish_api_event(event_id, status="Processed")
        return {
            "success": True,
            "inbound_event_id": event_id,
            "correlation_id": correlation_id,
            "created_count": len(purchase_orders),
            "purchase_order_ids": [
                row.purchase_order_id for row in purchase_orders
            ],
        }
    except ValueError as exc:
        session.rollback()
        finish_api_event(event_id, status="Failed", error_message=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        session.close()


@router.get("")
def get_purchase_orders() -> dict:
    session = SessionLocal()

    try:
        query = (
            session.query(PurchaseOrder, Product, Supplier)
            .join(
                Product,
                Product.product_id == PurchaseOrder.product_id,
            )
            .join(
                Supplier,
                Supplier.supplier_id == PurchaseOrder.supplier_id,
            )
        )
        rows = (
            exclude_legacy_demo_purchase_orders(query)
            .order_by(PurchaseOrder.purchase_order_id.desc())
            .all()
        )
        results = [
            {
                "purchase_order_id": purchase_order.purchase_order_id,
                "order_number": purchase_order.order_number,
                "product_id": purchase_order.product_id,
                "product_name": product.product_name,
                "supplier_id": purchase_order.supplier_id,
                "supplier_name": supplier.supplier_name,
                "quantity": purchase_order.quantity,
                "unit_cost": float(purchase_order.unit_cost),
                "total_amount": float(purchase_order.total_amount),
                "status": purchase_order.status,
                "order_date": purchase_order.order_date,
                "expected_delivery_date": (
                    purchase_order.expected_delivery_date
                ),
                "created_by": purchase_order.created_by,
            }
            for purchase_order, product, supplier in rows
        ]

        return {
            "success": True,
            "count": len(results),
            "data": results,
        }

    finally:
        session.close()
