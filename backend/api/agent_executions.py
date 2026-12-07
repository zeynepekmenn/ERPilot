from fastapi import APIRouter
from sqlalchemy.orm import Session

from backend.database.database import engine
from backend.models.agent_execution import AgentExecution

router = APIRouter(
    prefix="/agent-executions",
    tags=["Agent Executions"],
)


@router.get("/")
def get_agent_executions():
    session = Session(engine)

    try:
        executions = (
            session.query(AgentExecution)
            .order_by(AgentExecution.execution_id.desc())
            .all()
        )

        return executions

    finally:
        session.close()