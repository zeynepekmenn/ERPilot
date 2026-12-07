from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class AgentExecution(Base):
    __tablename__ = "AgentExecutions"

    execution_id: Mapped[int] = mapped_column(
        "ExecutionID",
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    decision_log_id: Mapped[int] = mapped_column(
        "DecisionLogID",
        Integer,
        ForeignKey("DecisionLogs.DecisionLogID"),
        nullable=False,
    )

    reasoning: Mapped[str] = mapped_column(
        "Reasoning",
        Text,
        nullable=False,
    )

    confidence: Mapped[float | None] = mapped_column(
        "Confidence",
        Float,
        nullable=True,
    )

    priority: Mapped[str | None] = mapped_column(
        "Priority",
        String(50),
        nullable=True,
    )

    tool_name: Mapped[str | None] = mapped_column(
        "ToolName",
        String(150),
        nullable=True,
    )

    tool_parameters: Mapped[str | None] = mapped_column(
        "ToolParameters",
        Text,
        nullable=True,
    )

    tool_result: Mapped[str | None] = mapped_column(
        "ToolResult",
        Text,
        nullable=True,
    )

    execution_status: Mapped[str] = mapped_column(
        "ExecutionStatus",
        String(50),
        nullable=False,
        default="Created",
    )

    started_at: Mapped[datetime] = mapped_column(
        "StartedAt",
        DateTime,
        nullable=False,
        default=utc_now,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        "CompletedAt",
        DateTime,
        nullable=True,
    )