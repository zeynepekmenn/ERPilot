import json

from fastapi import APIRouter, Query

from backend.database.database import SessionLocal
from backend.models.audit_event import AuditEvent
from backend.models.inbound_event import InboundEvent
from backend.models.rule_run import RuleRun

router = APIRouter(
    prefix="/audit",
    tags=["SQL Audit Trail"],
)


def _decode(value: str | None):
    if value is None:
        return None
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


@router.get("/events")
def get_audit_events(
    limit: int = Query(default=200, ge=1, le=1000),
) -> dict:
    db = SessionLocal()
    try:
        rows = (
            db.query(AuditEvent)
            .order_by(AuditEvent.audit_event_id.desc())
            .limit(limit)
            .all()
        )
        return {
            "success": True,
            "count": len(rows),
            "data": [
                {
                    "audit_event_id": row.audit_event_id,
                    "correlation_id": row.correlation_id,
                    "event_type": row.event_type,
                    "entity_type": row.entity_type,
                    "entity_id": row.entity_id,
                    "operation": row.operation,
                    "actor": row.actor,
                    "source": row.source,
                    "source_reference": row.source_reference,
                    "before": _decode(row.before_json),
                    "after": _decode(row.after_json),
                    "metadata": _decode(row.metadata_json),
                    "created_at": row.created_at,
                }
                for row in rows
            ],
        }
    finally:
        db.close()


@router.get("/inbound-events")
def get_inbound_events(
    limit: int = Query(default=200, ge=1, le=1000),
) -> dict:
    db = SessionLocal()
    try:
        rows = (
            db.query(InboundEvent)
            .order_by(InboundEvent.inbound_event_id.desc())
            .limit(limit)
            .all()
        )
        return {
            "success": True,
            "count": len(rows),
            "data": [
                {
                    "inbound_event_id": row.inbound_event_id,
                    "idempotency_key": row.idempotency_key,
                    "source_type": row.source_type,
                    "event_type": row.event_type,
                    "source_reference": row.source_reference,
                    "payload": _decode(row.payload_json),
                    "status": row.status,
                    "error_message": row.error_message,
                    "received_at": row.received_at,
                    "processed_at": row.processed_at,
                }
                for row in rows
            ],
        }
    finally:
        db.close()


@router.get("/rule-runs")
def get_rule_runs(
    limit: int = Query(default=100, ge=1, le=1000),
) -> dict:
    db = SessionLocal()
    try:
        rows = (
            db.query(RuleRun)
            .order_by(RuleRun.rule_run_id.desc())
            .limit(limit)
            .all()
        )
        return {
            "success": True,
            "count": len(rows),
            "data": [
                {
                    "rule_run_id": row.rule_run_id,
                    "correlation_id": row.correlation_id,
                    "trigger_source": row.trigger_source,
                    "status": row.status,
                    "demand_spike_count": row.demand_spike_count,
                    "supplier_delay_count": (
                        row.supplier_delay_count
                    ),
                    "price_anomaly_count": (
                        row.price_anomaly_count
                    ),
                    "action_count": row.action_count,
                    "error_message": row.error_message,
                    "started_at": row.started_at,
                    "completed_at": row.completed_at,
                }
                for row in rows
            ],
        }
    finally:
        db.close()
