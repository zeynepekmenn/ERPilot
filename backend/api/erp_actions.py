import json

from fastapi import APIRouter

from backend.database.database import SessionLocal
from backend.models.erp_action import ERPAction

router = APIRouter(
    prefix="/erp-actions",
    tags=["ERP Actions"],
)


@router.get("")
def get_erp_actions() -> dict:
    session = SessionLocal()

    try:
        actions = (
            session.query(ERPAction)
            .order_by(ERPAction.action_id.desc())
            .all()
        )
        results = []

        for action in actions:
            try:
                result = json.loads(action.result_json)
            except json.JSONDecodeError:
                result = {"raw": action.result_json}

            results.append(
                {
                    "action_id": action.action_id,
                    "action_key": action.action_key,
                    "scenario_name": action.scenario_name,
                    "action_name": action.action_name,
                    "entity_type": action.entity_type,
                    "entity_id": action.entity_id,
                    "source_reference": action.source_reference,
                    "status": action.status,
                    "result": result,
                    "created_at": action.created_at,
                    "completed_at": action.completed_at,
                }
            )

        return {
            "success": True,
            "count": len(results),
            "data": results,
        }

    finally:
        session.close()
