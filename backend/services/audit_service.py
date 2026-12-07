import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy.orm import Session

from backend.models.audit_event import AuditEvent


def new_correlation_id() -> str:
    return uuid4().hex


def _json_default(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"{type(value).__name__} is not JSON serializable")


def json_payload(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        default=_json_default,
        sort_keys=True,
    )


def record_audit_event(
    db: Session,
    *,
    correlation_id: str,
    event_type: str,
    entity_type: str,
    entity_id: str | int | None,
    operation: str,
    actor: str,
    source: str,
    source_reference: str | None = None,
    before: Any = None,
    after: Any = None,
    metadata: Any = None,
) -> AuditEvent:
    event = AuditEvent(
        correlation_id=correlation_id,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        operation=operation,
        actor=actor[:150],
        source=source[:80],
        source_reference=(
            source_reference[:200] if source_reference else None
        ),
        before_json=json_payload(before) if before is not None else None,
        after_json=json_payload(after) if after is not None else None,
        metadata_json=(
            json_payload(metadata) if metadata is not None else None
        ),
    )
    db.add(event)
    db.flush()
    return event
