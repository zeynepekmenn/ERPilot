import hashlib
from typing import Any

from sqlalchemy.orm import Session

from backend.models.agent_alert import AgentAlert
from backend.models.agent_execution import AgentExecution
from backend.models.decision_log import DecisionLog
from backend.services.audit_service import record_audit_event


SCENARIO_TITLES = {
    "DemandSpike": "Talep patlaması aksiyonu",
    "SupplierDelay": "Tedarikçi gecikmesi aksiyonu",
    "PriceAnomaly": "Fiyat anomalisi aksiyonu",
}


def _severity(status: str, priority: str | None) -> str:
    if status == "Failed":
        return "Critical"
    if status == "PendingApproval":
        return "Warning"
    if priority in {"Critical", "High"}:
        return "High"
    return "Info"


def _entity_details(
    tool_parameters: dict[str, Any],
) -> tuple[str | None, str | None, str | None]:
    purchase_order = (
        tool_parameters.get("created_purchase_order")
        or tool_parameters.get("mitigation_purchase_order")
        or {}
    )
    purchase_order_id = (
        purchase_order.get("purchase_order_id")
        or tool_parameters.get("purchase_order_id")
        or tool_parameters.get("source_purchase_order_id")
    )
    order_number = (
        purchase_order.get("order_number")
        or tool_parameters.get("order_number")
        or tool_parameters.get("source_order_number")
    )
    if purchase_order_id is not None or order_number:
        return (
            "PurchaseOrder",
            str(purchase_order_id) if purchase_order_id is not None else None,
            str(order_number) if order_number else None,
        )
    return None, None, None


def create_agent_alert(
    db: Session,
    *,
    execution: AgentExecution,
    decision: dict[str, Any],
    tool_result: dict[str, Any],
) -> AgentAlert:
    existing = (
        db.query(AgentAlert)
        .filter(AgentAlert.execution_id == execution.execution_id)
        .first()
    )
    if existing is not None:
        return existing

    decision_log = db.get(DecisionLog, execution.decision_log_id)
    scenario_name = (
        decision_log.scenario_name
        if decision_log is not None
        else str(decision.get("event_type") or "Unknown")
    )
    status = str(
        tool_result.get("execution_status")
        or execution.execution_status
        or "Completed"
    )
    tool_parameters = tool_result.get("tool_parameters") or {}
    if not isinstance(tool_parameters, dict):
        tool_parameters = {}
    entity_type, entity_id, source_reference = _entity_details(
        tool_parameters
    )
    alert = AgentAlert(
        execution_id=execution.execution_id,
        decision_log_id=execution.decision_log_id,
        scenario_name=scenario_name,
        severity=_severity(status, execution.priority),
        title=SCENARIO_TITLES.get(
            scenario_name,
            "ERPilot aksiyonu",
        ),
        message=str(
            tool_result.get("tool_result")
            or "ERPilot aksiyonu tamamlandı."
        ),
        status=status,
        entity_type=entity_type,
        entity_id=entity_id,
        source_reference=source_reference,
    )
    db.add(alert)
    db.flush()
    correlation_id = hashlib.sha256(
        f"AgentAlert:{alert.alert_id}:{execution.execution_id}".encode(
            "utf-8"
        )
    ).hexdigest()[:32]
    record_audit_event(
        db,
        correlation_id=correlation_id,
        event_type="AgentAlertCreated",
        entity_type="AgentAlert",
        entity_id=alert.alert_id,
        operation="INSERT",
        actor="ERPilot",
        source=str(decision.get("source") or "RuleEngine"),
        source_reference=source_reference,
        after={
            "alert_id": alert.alert_id,
            "execution_id": alert.execution_id,
            "decision_log_id": alert.decision_log_id,
            "scenario_name": alert.scenario_name,
            "severity": alert.severity,
            "title": alert.title,
            "status": alert.status,
            "entity_type": alert.entity_type,
            "entity_id": alert.entity_id,
            "source_reference": alert.source_reference,
        },
    )
    return alert
