from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.database.database import SessionLocal
from backend.services.erp_action_service import resolve_demand_spike_approval


router = APIRouter(
    prefix="/demand-spike-approvals",
    tags=["Demand Spike Approvals"],
)


class DemandSpikeResolution(BaseModel):
    choice: Literal["approve_order", "reject_order"]
    supplier_id: int | None = Field(default=None, gt=0)
    actor: str = Field(default="ERP Kullanıcısı", min_length=2, max_length=150)


@router.post("/{approval_request_id}/resolve")
def resolve_demand_spike(
    approval_request_id: int,
    payload: DemandSpikeResolution,
) -> dict:
    db = SessionLocal()
    try:
        return resolve_demand_spike_approval(
            db,
            approval_request_id=approval_request_id,
            choice=payload.choice,
            supplier_id=payload.supplier_id,
            actor=payload.actor,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    finally:
        db.close()
