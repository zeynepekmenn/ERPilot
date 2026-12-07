from fastapi import APIRouter
from sqlalchemy import desc

from backend.database.database import SessionLocal
from backend.models.decision_log import DecisionLog

router = APIRouter(
    prefix="/decision-logs",
    tags=["Decision Logs"],
)


@router.get("")
def get_decision_logs() -> dict:
    session = SessionLocal()

    try:
        decision_logs = (
            session.query(DecisionLog)
            .order_by(desc(DecisionLog.created_at))
            .all()
        )

        results = []

        for log in decision_logs:
            results.append(
                {
                    "decision_log_id": log.decision_log_id,
                    "product_id": log.product_id,
                    "scenario_name": log.scenario_name,
                    "decision": log.decision,
                    "reason": log.reason,
                    "status": log.status,
                    "created_at": (
                        log.created_at.isoformat()
                        if log.created_at
                        else None
                    ),
                }
            )

        return {
            "success": True,
            "count": len(results),
            "data": results,
        }

    finally:
        session.close()