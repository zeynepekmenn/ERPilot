from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from backend.api.dependencies import require_operations_api_key
from backend.database.database import SessionLocal
from backend.models.inventory import Inventory
from backend.models.product import Product
from backend.models.stock_movement import StockMovement
from backend.models.warehouse import Warehouse
from backend.services.api_event_service import (
    finish_api_event,
    start_api_event,
)
from backend.services.audit_service import new_correlation_id
from backend.services.operations_service import adjust_inventory

router = APIRouter(
    prefix="/inventory",
    tags=["Real Inventory"],
)


class InventoryAdjustmentCreate(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=160)
    product_id: int = Field(gt=0)
    warehouse_id: int = Field(gt=0)
    quantity_delta: int = 0
    reserved_delta: int = 0
    reason: str = Field(min_length=3, max_length=500)
    reference: str = Field(min_length=3, max_length=150)
    actor: str = Field(min_length=2, max_length=150)
    source: str = Field(default="OperationsAPI", max_length=80)

    @model_validator(mode="after")
    def require_delta(self):
        if self.quantity_delta == 0 and self.reserved_delta == 0:
            raise ValueError("At least one delta must be non-zero.")
        return self


@router.post(
    "/adjustments",
    dependencies=[Depends(require_operations_api_key)],
)
def create_inventory_adjustment(
    payload: InventoryAdjustmentCreate,
) -> dict:
    data = payload.model_dump(mode="json")
    event_id, replay, event_status = start_api_event(
        idempotency_key=payload.idempotency_key,
        event_type="InventoryAdjustmentRequested",
        source_reference=payload.reference,
        payload=data,
    )
    if replay:
        return {
            "success": True,
            "idempotent_replay": True,
            "inbound_event_id": event_id,
            "event_status": event_status,
        }
    db = SessionLocal()
    try:
        inventory = adjust_inventory(
            db,
            product_id=payload.product_id,
            warehouse_id=payload.warehouse_id,
            quantity_delta=payload.quantity_delta,
            reserved_delta=payload.reserved_delta,
            reason=payload.reason,
            reference=payload.reference,
            actor=payload.actor,
            source=payload.source,
            correlation_id=new_correlation_id(),
        )
        db.commit()
        finish_api_event(event_id, status="Processed")
        return {
            "success": True,
            "inbound_event_id": event_id,
            "inventory_id": inventory.inventory_id,
            "quantity_on_hand": inventory.quantity_on_hand,
            "reserved_quantity": inventory.reserved_quantity,
            "available_quantity": (
                inventory.quantity_on_hand
                - inventory.reserved_quantity
            ),
        }
    except ValueError as exc:
        db.rollback()
        finish_api_event(event_id, status="Failed", error_message=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        db.close()


@router.get("")
def get_inventory() -> dict:
    db = SessionLocal()
    try:
        rows = (
            db.query(Inventory, Product, Warehouse)
            .outerjoin(
                Product,
                Product.product_id == Inventory.product_id,
            )
            .outerjoin(
                Warehouse,
                Warehouse.warehouse_id == Inventory.warehouse_id,
            )
            .order_by(Inventory.inventory_id)
            .all()
        )
        return {
            "success": True,
            "data": [
                {
                    "inventory_id": inventory.inventory_id,
                    "product_id": inventory.product_id,
                    "sku": product.sku if product else None,
                    "product_name": (
                        product.product_name
                        if product
                        else f"Ürün #{inventory.product_id}"
                    ),
                    "warehouse_id": inventory.warehouse_id,
                    "warehouse_name": (
                        warehouse.warehouse_name
                        if warehouse
                        else f"Depo #{inventory.warehouse_id}"
                    ),
                    "warehouse_city": (
                        warehouse.city if warehouse else None
                    ),
                    "warehouse_country": (
                        warehouse.country if warehouse else None
                    ),
                    "quantity_on_hand": inventory.quantity_on_hand,
                    "reserved_quantity": inventory.reserved_quantity,
                    "available_quantity": (
                        inventory.quantity_on_hand
                        - inventory.reserved_quantity
                    ),
                    "last_updated": inventory.last_updated,
                }
                for inventory, product, warehouse in rows
            ],
        }
    finally:
        db.close()


@router.get("/movements")
def get_stock_movements() -> dict:
    db = SessionLocal()
    try:
        rows = (
            db.query(StockMovement)
            .order_by(StockMovement.stock_movement_id.desc())
            .all()
        )
        return {
            "success": True,
            "count": len(rows),
            "data": [
                {
                    "stock_movement_id": row.stock_movement_id,
                    "product_id": row.product_id,
                    "warehouse_id": row.warehouse_id,
                    "movement_type": row.movement_type,
                    "quantity": row.quantity,
                    "reference_type": row.reference_type,
                    "reference_id": row.reference_id,
                    "movement_date": row.movement_date,
                    "notes": row.notes,
                }
                for row in rows
            ],
        }
    finally:
        db.close()
