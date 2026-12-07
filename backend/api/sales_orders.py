from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.api.dependencies import require_operations_api_key
from backend.database.database import SessionLocal
from backend.models.order_item import OrderItem
from backend.models.sales_order import SalesOrder
from backend.rule_engine.demand_spike_rule import check_demand_spike
from backend.rule_engine.rule_engine import process_cases
from backend.services.api_event_service import (
    finish_api_event,
    start_api_event,
)
from backend.services.audit_service import new_correlation_id
from backend.services.data_origin_service import exclude_legacy_demo_sales
from backend.services.operations_service import create_completed_sale

router = APIRouter(
    prefix="/sales-orders",
    tags=["Real Sales"],
)


class SaleItemCreate(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    unit_price: Decimal | None = Field(default=None, gt=0)


class CompletedSaleCreate(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=160)
    order_number: str = Field(min_length=3, max_length=50)
    customer_id: int = Field(gt=0)
    warehouse_id: int = Field(gt=0)
    items: list[SaleItemCreate] = Field(min_length=1)
    occurred_at: datetime | None = None
    use_reserved_stock: bool = False
    trigger_rules: bool = True
    actor: str = Field(min_length=2, max_length=150)
    source: str = Field(default="OperationsAPI", max_length=80)


@router.post(
    "/completed",
    dependencies=[Depends(require_operations_api_key)],
)
def record_completed_sale(payload: CompletedSaleCreate) -> dict:
    data = payload.model_dump(mode="json")
    event_id, replay, event_status = start_api_event(
        idempotency_key=payload.idempotency_key,
        event_type="CompletedSaleReceived",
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

    db = SessionLocal()
    try:
        order, order_replay = create_completed_sale(
            db,
            order_number=payload.order_number,
            customer_id=payload.customer_id,
            warehouse_id=payload.warehouse_id,
            items=[
                item.model_dump(mode="python")
                for item in payload.items
            ],
            occurred_at=payload.occurred_at,
            use_reserved_stock=payload.use_reserved_stock,
            actor=payload.actor,
            source=payload.source,
            correlation_id=new_correlation_id(),
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        finish_api_event(event_id, status="Failed", error_message=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        db.close()

    triggered_cases: list[dict] = []
    outcomes: list[dict] = []
    rule_error = None
    if payload.trigger_rules and not order_replay:
        try:
            product_ids = sorted(
                {item.product_id for item in payload.items}
            )
            triggered_cases = check_demand_spike(
                product_ids=product_ids
            )
            outcomes = process_cases(triggered_cases)
        except Exception as exc:  # noqa: BLE001 - post-sale agent boundary
            rule_error = str(exc)

    finish_api_event(
        event_id,
        status=(
            "ProcessedWithRuleError" if rule_error else "Processed"
        ),
        error_message=rule_error,
    )
    return {
        "success": True,
        "inbound_event_id": event_id,
        "sales_order_id": order.sales_order_id,
        "order_number": order.order_number,
        "status": order.status,
        "total_amount": float(order.total_amount),
        "idempotent_order_replay": order_replay,
        "triggered_case_count": len(triggered_cases),
        "rule_outcomes": outcomes,
        "rule_error": rule_error,
    }


@router.get("")
def get_sales_orders() -> dict:
    db = SessionLocal()
    try:
        orders = (
            exclude_legacy_demo_sales(db.query(SalesOrder))
            .order_by(SalesOrder.sales_order_id.desc())
            .all()
        )
        data = []
        for order in orders:
            items = (
                db.query(OrderItem)
                .filter(
                    OrderItem.sales_order_id == order.sales_order_id
                )
                .order_by(OrderItem.order_item_id)
                .all()
            )
            data.append(
                {
                    "sales_order_id": order.sales_order_id,
                    "order_number": order.order_number,
                    "customer_id": order.customer_id,
                    "order_date": order.order_date,
                    "status": order.status,
                    "total_amount": float(order.total_amount),
                    "items": [
                        {
                            "order_item_id": item.order_item_id,
                            "product_id": item.product_id,
                            "quantity": item.quantity,
                            "unit_price": float(item.unit_price),
                            "line_total": float(item.line_total),
                        }
                        for item in items
                    ],
                }
            )
        return {"success": True, "count": len(data), "data": data}
    finally:
        db.close()
