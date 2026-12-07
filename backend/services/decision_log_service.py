from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from backend.database.database import engine
from backend.models.decision_log import DecisionLog
from backend.services.action_key_service import build_action_key

DECISION_DEDUPLICATION_HOURS = 24


def utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def was_decision_recently_recorded(
    case: dict,
    decision: dict,
    cooldown_hours: int = DECISION_DEDUPLICATION_HOURS,
) -> bool:
    action_key = build_action_key(case, decision)

    session = Session(engine)

    try:
        query = session.query(DecisionLog).filter(
            DecisionLog.product_id == case.get("product_id"),
            DecisionLog.scenario_name
            == case.get("rule_type", "Unknown"),
            DecisionLog.decision
            == decision.get("action", "NoAction"),
            DecisionLog.status.in_(
                ("Completed", "PendingApproval")
            ),
            DecisionLog.reason.contains(
                f"ActionKey:{action_key}"
            ),
            DecisionLog.created_at
            >= utc_now() - timedelta(
                hours=cooldown_hours
            ),
        )

        return query.first() is not None

    finally:
        session.close()


def determine_log_status(
    decision: dict,
    tool_result: dict[str, Any] | None,
) -> str:
    if not tool_result:
        return (
            "PendingApproval"
            if decision.get("requires_approval", False)
            else "Completed"
        )

    execution_status = tool_result.get(
        "execution_status"
    )

    if execution_status == "Failed":
        return "Failed"

    if execution_status == "PendingApproval":
        return "PendingApproval"

    if decision.get("requires_approval", False):
        return "PendingApproval"

    return "Completed"


def save_decision_log(
    case: dict,
    decision: dict,
    tool_result: dict[str, Any] | None = None,
) -> DecisionLog | None:
    session = Session(engine)

    try:
        reason = decision.get(
            "reason",
            case.get(
                "reason",
                "No reason provided.",
            ),
        ) or "No reason provided."

        reason = str(reason)
        order_number = case.get("order_number")
        action_key = build_action_key(case, decision)

        if order_number and str(order_number) not in reason:
            reason = f"{order_number}: {reason}"

        reason = f"{reason} ActionKey:{action_key}"

        decision_log = DecisionLog(
            product_id=case["product_id"],
            scenario_name=case.get(
                "rule_type",
                "Unknown",
            ),
            decision=decision.get(
                "action",
                "NoAction",
            ),
            reason=reason,
            status=determine_log_status(
                decision,
                tool_result,
            ),
        )

        session.add(decision_log)
        session.commit()
        session.refresh(decision_log)

        print("\n==============================")
        print("DECISION LOG SAVED")
        print("==============================")
        print(
            f"Decision Log ID: "
            f"{decision_log.decision_log_id}"
        )
        print(
            f"Scenario: "
            f"{decision_log.scenario_name}"
        )
        print(
            f"Decision: "
            f"{decision_log.decision}"
        )
        print(
            f"Status: "
            f"{decision_log.status}"
        )
        print("==============================")

        return decision_log

    except Exception as exc:
        session.rollback()
        print(
            f"Decision log save error: {exc}"
        )
        return None

    finally:
        session.close()
