from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from backend.api.dependencies import require_operations_api_key
from backend.database.database import SessionLocal
from backend.database.purchase_order_validator import (
    get_purchase_order_context,
)
from backend.models.approval_request import ApprovalRequest
from backend.models.price_proposal import PriceProposal
from backend.models.supplier_message import SupplierMessage
from backend.rule_engine.price_anomaly_rule import (
    check_price_anomaly,
)
from backend.rule_engine.rule_engine import process_cases
from backend.services.api_event_service import (
    finish_api_event,
    start_api_event,
)
from backend.services.audit_service import new_correlation_id
from backend.services.operations_service import create_price_proposal

router = APIRouter(
    prefix="/supplier-events",
    tags=["Real Supplier Events"],
)


class SupplierDelayCreate(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=160)
    order_number: str = Field(min_length=3, max_length=50)
    sender_email: str = Field(min_length=3, max_length=150)
    old_delivery_date: datetime
    new_delivery_date: datetime
    actor: str = Field(min_length=2, max_length=150)
    source: str = Field(default="SupplierAPI", max_length=80)


class SupplierPriceProposalCreate(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=160)
    order_number: str = Field(min_length=3, max_length=50)
    sender_email: str = Field(min_length=3, max_length=150)
    old_unit_cost: Decimal | None = Field(default=None, gt=0)
    proposed_unit_cost: Decimal = Field(gt=0)
    currency: str = Field(default="TRY", max_length=10)
    effective_date: datetime | None = None
    actor: str = Field(min_length=2, max_length=150)
    source: str = Field(default="SupplierAPI", max_length=80)


def _verified_context(order_number: str, sender_email: str) -> dict:
    context = get_purchase_order_context(order_number.strip().upper())
    if context is None:
        raise ValueError("Purchase order could not be found.")
    expected = str(context.get("supplier_email") or "").lower().strip()
    actual = sender_email.lower().strip()
    if not expected or actual != expected:
        raise ValueError(
            "The sender email does not match the supplier email stored "
            "for this purchase order."
        )
    return context


@router.post(
    "/delivery-delays",
    dependencies=[Depends(require_operations_api_key)],
)
def submit_delivery_delay(payload: SupplierDelayCreate) -> dict:
    data = payload.model_dump(mode="json")
    event_id, replay, event_status = start_api_event(
        idempotency_key=payload.idempotency_key,
        event_type="SupplierDeliveryDelay",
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
    try:
        context = _verified_context(
            payload.order_number,
            payload.sender_email,
        )
        delay_days = (
            payload.new_delivery_date.date()
            - payload.old_delivery_date.date()
        ).days
        if delay_days <= 0:
            raise ValueError(
                "The new delivery date must be later than the old date."
            )
        case = {
            **context,
            "rule_type": "SupplierDelay",
            "delay_days": delay_days,
            "old_delivery_date": payload.old_delivery_date,
            "new_delivery_date": payload.new_delivery_date,
            "sender_email": payload.sender_email.lower().strip(),
            "sender_verified": True,
            "inbound_event_id": event_id,
            "source_reference": f"InboundEvent:{event_id}",
            "reason": (
                f"The verified supplier postponed "
                f"{context['order_number']} by {delay_days} day(s)."
            ),
        }
        outcomes = process_cases([case])
        finish_api_event(event_id, status="Processed")
        return {
            "success": True,
            "inbound_event_id": event_id,
            "delay_days": delay_days,
            "outcomes": outcomes,
        }
    except ValueError as exc:
        finish_api_event(event_id, status="Rejected", error_message=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        finish_api_event(event_id, status="Failed", error_message=str(exc))
        raise


@router.post(
    "/price-proposals",
    dependencies=[Depends(require_operations_api_key)],
)
def submit_price_proposal(
    payload: SupplierPriceProposalCreate,
) -> dict:
    data = payload.model_dump(mode="json")
    event_id, replay, event_status = start_api_event(
        idempotency_key=payload.idempotency_key,
        event_type="SupplierPriceProposal",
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
        context = _verified_context(
            payload.order_number,
            payload.sender_email,
        )
        proposal, proposal_replay = create_price_proposal(
            db,
            proposal_key=payload.idempotency_key,
            purchase_order_id=context["purchase_order_id"],
            proposed_unit_cost=payload.proposed_unit_cost,
            old_unit_cost=payload.old_unit_cost,
            currency=payload.currency,
            effective_date=payload.effective_date,
            source=payload.source,
            source_reference=f"InboundEvent:{event_id}",
            actor=payload.actor,
            correlation_id=new_correlation_id(),
        )
        db.commit()
    except ValueError as exc:
        db.rollback()
        finish_api_event(event_id, status="Rejected", error_message=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        db.close()

    try:
        cases = check_price_anomaly(
            proposal_ids=[proposal.price_proposal_id]
        )
        db = SessionLocal()
        try:
            stored = db.get(
                PriceProposal,
                proposal.price_proposal_id,
            )
            if stored is not None:
                stored.status = (
                    "AnomalyDetected" if cases else "BelowThreshold"
                )
                db.commit()
        finally:
            db.close()
        outcomes = process_cases(cases)
        finish_api_event(event_id, status="Processed")
        return {
            "success": True,
            "inbound_event_id": event_id,
            "price_proposal_id": proposal.price_proposal_id,
            "increase_percentage": float(
                proposal.increase_percentage
            ),
            "anomaly_detected": bool(cases),
            "idempotent_proposal_replay": proposal_replay,
            "outcomes": outcomes,
        }
    except Exception as exc:
        finish_api_event(event_id, status="Failed", error_message=str(exc))
        raise


@router.get("")
def get_supplier_events() -> dict:
    db = SessionLocal()
    try:
        proposals = (
            db.query(PriceProposal)
            .order_by(PriceProposal.price_proposal_id.desc())
            .all()
        )
        messages = (
            db.query(SupplierMessage)
            .order_by(SupplierMessage.supplier_message_id.desc())
            .all()
        )
        approvals = (
            db.query(ApprovalRequest)
            .order_by(ApprovalRequest.approval_request_id.desc())
            .all()
        )
        return {
            "success": True,
            "price_proposals": [
                {
                    "price_proposal_id": row.price_proposal_id,
                    "purchase_order_id": row.purchase_order_id,
                    "supplier_id": row.supplier_id,
                    "old_unit_cost": float(row.old_unit_cost),
                    "proposed_unit_cost": float(
                        row.proposed_unit_cost
                    ),
                    "increase_percentage": float(
                        row.increase_percentage
                    ),
                    "currency": row.currency,
                    "status": row.status,
                    "source": row.source,
                    "source_reference": row.source_reference,
                    "created_at": row.created_at,
                }
                for row in proposals
            ],
            "supplier_messages": [
                {
                    "supplier_message_id": row.supplier_message_id,
                    "imap_uid": row.imap_uid,
                    "sender_email": row.sender_email,
                    "subject": row.subject,
                    "purchase_order_number": (
                        row.purchase_order_number
                    ),
                    "event_type": row.event_type,
                    "sender_verified": row.sender_verified,
                    "processing_status": row.processing_status,
                    "error_message": row.error_message,
                    "received_at": row.received_at,
                    "processed_at": row.processed_at,
                }
                for row in messages
            ],
            "approval_requests": [
                {
                    "approval_request_id": (
                        row.approval_request_id
                    ),
                    "scenario_name": row.scenario_name,
                    "action_name": row.action_name,
                    "entity_type": row.entity_type,
                    "entity_id": row.entity_id,
                    "source_reference": row.source_reference,
                    "amount": (
                        float(row.amount)
                        if row.amount is not None
                        else None
                    ),
                    "currency": row.currency,
                    "status": row.status,
                    "reason": row.reason,
                    "created_at": row.created_at,
                }
                for row in approvals
            ],
        }
    finally:
        db.close()
