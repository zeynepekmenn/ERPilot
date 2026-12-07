from backend.ai_engine.erp_decision_engine import make_erp_decision
from backend.database.database import SessionLocal
from backend.models.base import utc_now
from backend.models.rule_run import RuleRun
from backend.rule_engine.demand_spike_rule import check_demand_spike
from backend.rule_engine.price_anomaly_rule import check_price_anomaly
from backend.rule_engine.supplier_delay_rule import check_supplier_delay
from backend.services.agent_execution_service import (
    save_agent_execution,
)
from backend.services.decision_log_service import (
    save_decision_log,
    was_decision_recently_recorded,
)
from backend.services.audit_service import (
    new_correlation_id,
    record_audit_event,
)
from backend.tool_calling.tool_executor import execute_tool


def process_cases(cases: list[dict]) -> list[dict]:
    outcomes: list[dict] = []
    for case in cases:
        decision = make_erp_decision(case)

        if was_decision_recently_recorded(case, decision):
            print("\n==============================")
            print("DUPLICATE DECISION SKIPPED")
            print("==============================")
            print(f"Rule: {case.get('rule_type', '-')}")
            print(
                "Record: "
                f"{case.get('order_number', case.get('product_name', '-'))}"
            )
            print(f"Action: {decision.get('action', '-')}")
            print("Cooldown: 24 hours")
            print("==============================")
            outcomes.append(
                {
                    "rule_type": case.get("rule_type"),
                    "source_reference": case.get(
                        "source_reference",
                        case.get(
                            "order_number",
                            case.get("product_name"),
                        ),
                    ),
                    "action": decision.get("action"),
                    "status": "DuplicateSkipped",
                }
            )
            continue

        print("\n==============================")
        print("AI DECISION ENGINE")
        print("==============================")
        print(f"Product: {case.get('product_name', '-')}")
        print(f"Rule: {case.get('rule_type', '-')}")
        print(f"Selected Action: {decision.get('action', '-')}")
        print(f"Priority: {decision.get('priority', '-')}")
        print(f"Confidence: {decision.get('confidence', 0):.2f}")
        print(
            "Requires Approval: "
            f"{decision.get('requires_approval', False)}"
        )

        if "recommended_quantity" in decision:
            print(
                "Recommended Quantity: "
                f"{decision['recommended_quantity']}"
            )

        if "shipping_type" in decision:
            print(
                "Shipping Type: "
                f"{decision['shipping_type']}"
            )

        print(f"Reason: {decision.get('reason', '-')}")
        print("-" * 60)

        tool_result = execute_tool(case, decision)

        decision_log = save_decision_log(
            case,
            decision,
            tool_result,
        )

        execution = None
        if decision_log is not None:
            execution = save_agent_execution(
                decision_log_id=decision_log.decision_log_id,
                decision=decision,
                tool_result=tool_result,
            )
        outcomes.append(
            {
                "rule_type": case.get("rule_type"),
                "source_reference": case.get(
                    "source_reference",
                    case.get(
                        "order_number",
                        case.get("product_name"),
                    ),
                ),
                "action": decision.get("action"),
                "status": tool_result.get("execution_status"),
                "erp_action_id": tool_result.get("erp_action_id"),
                "decision_log_id": (
                    decision_log.decision_log_id
                    if decision_log is not None
                    else None
                ),
                "execution_id": (
                    execution.execution_id
                    if execution is not None
                    else None
                ),
                "tool_result": tool_result.get("tool_result"),
            }
        )
    return outcomes


def run_all_rules(
    trigger_source: str = "CLI",
    rule_types: set[str] | None = None,
) -> dict:
    correlation_id = new_correlation_id()
    db = SessionLocal()
    rule_run = RuleRun(
        correlation_id=correlation_id,
        trigger_source=trigger_source[:80],
        status="Running",
    )
    try:
        db.add(rule_run)
        db.commit()
        db.refresh(rule_run)
    finally:
        db.close()

    print("\n==============================")
    print("ERPILOT RULE ENGINE STARTED")
    print("==============================\n")

    try:
        enabled_rules = rule_types or {
            "DemandSpike",
            "SupplierDelay",
            "PriceAnomaly",
        }
        demand_spike_cases = (
            check_demand_spike() if "DemandSpike" in enabled_rules else []
        )
        supplier_delay_cases = (
            check_supplier_delay() if "SupplierDelay" in enabled_rules else []
        )
        price_anomaly_cases = (
            check_price_anomaly() if "PriceAnomaly" in enabled_rules else []
        )
        all_critical_cases = (
            demand_spike_cases
            + supplier_delay_cases
            + price_anomaly_cases
        )
        if not all_critical_cases:
            print("\nNo critical cases found.")
            outcomes: list[dict] = []
        else:
            outcomes = process_cases(all_critical_cases)

        db = SessionLocal()
        try:
            stored_run = db.get(RuleRun, rule_run.rule_run_id)
            if stored_run is not None:
                stored_run.status = "Completed"
                stored_run.demand_spike_count = len(
                    demand_spike_cases
                )
                stored_run.supplier_delay_count = len(
                    supplier_delay_cases
                )
                stored_run.price_anomaly_count = len(
                    price_anomaly_cases
                )
                stored_run.action_count = len(
                    [
                        outcome
                        for outcome in outcomes
                        if outcome["status"] != "DuplicateSkipped"
                    ]
                )
                stored_run.completed_at = utc_now()
                record_audit_event(
                    db,
                    correlation_id=correlation_id,
                    event_type="RuleEngineRunCompleted",
                    entity_type="RuleRun",
                    entity_id=stored_run.rule_run_id,
                    operation="UPDATE",
                    actor="ERPilot",
                    source=trigger_source,
                    source_reference=str(stored_run.rule_run_id),
                    before={"status": "Running"},
                    after={
                        "status": stored_run.status,
                        "demand_spike_count": (
                            stored_run.demand_spike_count
                        ),
                        "supplier_delay_count": (
                            stored_run.supplier_delay_count
                        ),
                        "price_anomaly_count": (
                            stored_run.price_anomaly_count
                        ),
                        "action_count": stored_run.action_count,
                    },
                )
                db.commit()
        finally:
            db.close()
    except Exception as exc:
        db = SessionLocal()
        try:
            stored_run = db.get(RuleRun, rule_run.rule_run_id)
            if stored_run is not None:
                stored_run.status = "Failed"
                stored_run.error_message = str(exc)
                stored_run.completed_at = utc_now()
                db.commit()
        finally:
            db.close()
        raise
    finally:
        print("\n==============================")
        print("RULE ENGINE FINISHED")
        print("==============================")

    return {
        "rule_run_id": rule_run.rule_run_id,
        "correlation_id": correlation_id,
        "status": "Completed",
        "demand_spike_count": len(demand_spike_cases),
        "supplier_delay_count": len(supplier_delay_cases),
        "price_anomaly_count": len(price_anomaly_cases),
        "outcomes": outcomes,
    }


if __name__ == "__main__":
    run_all_rules()
