from typing import Any

from sqlalchemy.orm import Session

from backend.models.base import utc_now
from backend.models.inbound_event import InboundEvent
from backend.services.audit_service import json_payload


def receive_inbound_event(
    db: Session,
    *,
    idempotency_key: str,
    source_type: str,
    event_type: str,
    source_reference: str | None,
    payload: dict[str, Any],
) -> tuple[InboundEvent, bool]:
    existing = (
        db.query(InboundEvent)
        .filter(InboundEvent.idempotency_key == idempotency_key)
        .first()
    )
    if existing is not None:
        return existing, True

    event = InboundEvent(
        idempotency_key=idempotency_key[:160],
        source_type=source_type[:80],
        event_type=event_type[:100],
        source_reference=(
            source_reference[:200] if source_reference else None
        ),
        payload_json=json_payload(payload),
        status="Received",
    )
    db.add(event)
    db.flush()
    return event, False


def complete_inbound_event(
    event: InboundEvent,
    *,
    status: str,
    error_message: str | None = None,
) -> None:
    event.status = status[:50]
    event.error_message = error_message
    event.processed_at = utc_now()
