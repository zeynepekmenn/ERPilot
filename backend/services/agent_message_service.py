from backend.database.database import SessionLocal
from backend.models.agent_message import AgentMessage


def save_agent_message(
    execution_id: int,
    decision: dict,
) -> AgentMessage | None:
    db = SessionLocal()

    try:
        content = (
            f"🧠 {decision.get('summary')}\n\n"
            f"Why it matters:\n"
            f"{decision.get('why_it_matters')}\n\n"
            f"Action taken:\n"
            f"{decision.get('action_summary')}\n\n"
            f"Expected outcome:\n"
            f"{decision.get('expected_outcome')}\n\n"
            f"Confidence: "
            f"{int((decision.get('confidence', 0) or 0) * 100)}%\n"
            f"{decision.get('confidence_reason')}"
        )

        message = AgentMessage(
            execution_id=execution_id,
            role="assistant",
            message_type="AgentBrief",
            short_summary=decision.get("summary"),
            content=content,
        )

        db.add(message)
        db.commit()
        db.refresh(message)

        return message

    except Exception as exc:
        db.rollback()
        print(exc)
        return None

    finally:
        db.close()