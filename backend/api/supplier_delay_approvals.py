from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from backend.database.database import SessionLocal
from backend.services.erp_action_service import (
    resolve_supplier_delay_approval,
)

router = APIRouter(
    prefix="/supplier-delay-approvals",
    tags=["Supplier Delay Approvals"],
)


class SupplierDelayResolution(BaseModel):
    choice: Literal[
        "wait_for_supplier",
        "reject_delay",
        "order_from_alternative",
    ]
    supplier_id: int | None = Field(default=None, gt=0)
    actor: str = Field(default="ERP Kullanıcısı", min_length=2, max_length=150)

    @model_validator(mode="after")
    def validate_supplier_choice(self):
        if self.choice == "order_from_alternative" and self.supplier_id is None:
            raise ValueError("Alternatif tedarikçi seçilmelidir.")
        return self


@router.post(
    "/{approval_request_id}/resolve",
)
def resolve_supplier_delay(
    approval_request_id: int,
    payload: SupplierDelayResolution,
) -> dict:
    db = SessionLocal()
    try:
        return resolve_supplier_delay_approval(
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
