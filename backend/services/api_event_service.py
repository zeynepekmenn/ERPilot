from typing import Any

from backend.database.database import SessionLocal
from backend.models.inbound_event import InboundEvent
from backend.services.inbound_event_service import (
    complete_inbound_event,
    receive_inbound_event,
)


def start_api_event(
    *,
    idempotency_key: str,
    event_type: str,
    source_reference: str | None,
    payload: dict[str, Any],
) -> tuple[int, bool, str]:
    db = SessionLocal()
    try:
        event, replay = receive_inbound_event(
            db,
            idempotency_key=idempotency_key,
            source_type="OperationsAPI",
            event_type=event_type,
            source_reference=source_reference,
            payload=payload,
        )
        db.commit()
        return event.inbound_event_id, replay, event.status
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def finish_api_event(
    inbound_event_id: int,
    *,
    status: str,
    error_message: str | None = None,
) -> None:
    db = SessionLocal()
    try:
        event = db.get(InboundEvent, inbound_event_id)
        if event is not None:
            complete_inbound_event(
                event,
                status=status,
                error_message=error_message,
            )
            db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
