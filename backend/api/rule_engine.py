from fastapi import APIRouter, Depends

from backend.api.dependencies import require_operations_api_key
from backend.rule_engine.rule_engine import run_all_rules

router = APIRouter(
    prefix="/run-rules",
    tags=["Rule Engine"],
)


@router.post("", dependencies=[Depends(require_operations_api_key)])
def run_rules() -> dict:
    result = run_all_rules(trigger_source="OperationsAPI")

    return {
        "success": True,
        "message": "Rule Engine executed successfully.",
        "data": result,
    }
