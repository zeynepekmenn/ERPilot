from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.database.database import SessionLocal
from backend.services.erp_action_service import (
    resolve_price_anomaly_approval,
)


router = APIRouter(
    prefix="/price-anomaly-approvals",
    tags=["Price Anomaly Approvals"],
)


class PriceAnomalyResolution(BaseModel):
    choice: Literal[
        "accept_price",
        "reject_price",
    ]
    actor: str = Field(default="ERP Kullanıcısı", min_length=2, max_length=150)


@router.post("/{approval_request_id}/resolve")
def resolve_price_anomaly(
    approval_request_id: int,
    payload: PriceAnomalyResolution,
) -> dict:
    db = SessionLocal()
    try:
        return resolve_price_anomaly_approval(
            db,
            approval_request_id=approval_request_id,
            choice=payload.choice,
            supplier_id=None,
            actor=payload.actor,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    finally:
        db.close()
