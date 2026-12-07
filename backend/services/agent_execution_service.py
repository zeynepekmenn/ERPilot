import json

from backend.database.database import SessionLocal
from backend.models.agent_execution import AgentExecution
from backend.services.agent_alert_service import create_agent_alert
from backend.services.agent_message_service import save_agent_message


def save_agent_execution(
    decision_log_id: int,
    decision: dict,
    tool_result: dict,
) -> AgentExecution | None:
    db = SessionLocal()

    try:
        execution = AgentExecution(
            decision_log_id=decision_log_id,
            reasoning=decision.get(
                "reason",
                "No reasoning provided.",
            ),
            confidence=decision.get("confidence"),
            priority=decision.get("priority"),
            tool_name=tool_result.get("tool_name"),
            tool_parameters=json.dumps(
                tool_result.get("tool_parameters", {}),
                ensure_ascii=False,
            ),
            tool_result=tool_result.get(
                "tool_result",
                "No tool result provided.",
            ),
            execution_status=tool_result.get(
                "execution_status",
                "Completed",
            ),
            started_at=tool_result.get("started_at"),
            completed_at=tool_result.get("completed_at"),
        )

        db.add(execution)
        db.flush()
        alert = create_agent_alert(
            db,
            execution=execution,
            decision=decision,
            tool_result=tool_result,
        )
        db.commit()
        db.refresh(execution)

        agent_message = save_agent_message(
            execution_id=execution.execution_id,
            decision=decision,
        )

        print("\n==============================")
        print("AGENT EXECUTION SAVED")
        print("==============================")
        print(f"Execution ID: {execution.execution_id}")
        print(f"Decision Log ID: {execution.decision_log_id}")
        print(f"Tool Name: {execution.tool_name}")
        print(f"Priority: {execution.priority}")
        print(f"Confidence: {execution.confidence}")
        print(f"Execution Status: {execution.execution_status}")
        print(f"Frontend Alert ID: {alert.alert_id}")

        if agent_message:
            print(
                f"Agent Message ID: "
                f"{agent_message.message_id}"
            )
        else:
            print("Agent Message: Could not be saved.")

        print("==============================")

        return execution

    except Exception as exc:
        db.rollback()

        print("\n==============================")
        print("AGENT EXECUTION SAVE ERROR")
        print("==============================")
        print(f"Error: {exc}")
        print("==============================")

        return None

    finally:
        db.close()
