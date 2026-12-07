from fastapi import APIRouter, Query

from backend.database.database import SessionLocal
from backend.models.agent_alert import AgentAlert

router = APIRouter(
    prefix="/alerts",
    tags=["Agent Alerts"],
)


@router.get("")
def get_alerts(
    limit: int = Query(default=100, ge=1, le=1000),
    after_id: int | None = Query(default=None, ge=0),
) -> dict:
    db = SessionLocal()
    try:
        query = db.query(AgentAlert)
        if after_id is not None:
            query = query.filter(AgentAlert.alert_id > after_id)
        rows = (
            query.order_by(AgentAlert.alert_id.desc())
            .limit(limit)
            .all()
        )
        return {
            "success": True,
            "count": len(rows),
            "data": [
                {
                    "alert_id": row.alert_id,
                    "execution_id": row.execution_id,
                    "decision_log_id": row.decision_log_id,
                    "scenario_name": row.scenario_name,
                    "severity": row.severity,
                    "title": row.title,
                    "message": row.message,
                    "status": row.status,
                    "entity_type": row.entity_type,
                    "entity_id": row.entity_id,
                    "source_reference": row.source_reference,
                    "created_at": row.created_at,
                }
                for row in rows
            ],
        }
    finally:
        db.close()
