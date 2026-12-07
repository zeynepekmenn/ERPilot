from fastapi import APIRouter
from sqlalchemy.orm import Session

from backend.database.database import engine
from backend.models.agent_message import AgentMessage

router = APIRouter(
    prefix="/agent-messages",
    tags=["Agent Messages"],
)


@router.get("/")
def get_agent_messages():
    session = Session(engine)

    try:
        messages = (
            session.query(AgentMessage)
            .order_by(AgentMessage.message_id.desc())
            .all()
        )

        return messages

    finally:
        session.close()