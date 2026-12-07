from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class AgentAlert(Base):
    """Persistent frontend notification created for an agent execution."""

    __tablename__ = "AgentAlerts"

    alert_id: Mapped[int] = mapped_column(
        "AlertID",
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    execution_id: Mapped[int] = mapped_column(
        "ExecutionID",
        Integer,
        ForeignKey("AgentExecutions.ExecutionID"),
        nullable=False,
        unique=True,
        index=True,
    )
    decision_log_id: Mapped[int] = mapped_column(
        "DecisionLogID",
        Integer,
        ForeignKey("DecisionLogs.DecisionLogID"),
        nullable=False,
        index=True,
    )
    scenario_name: Mapped[str] = mapped_column(
        "ScenarioName",
        String(100),
        nullable=False,
        index=True,
    )
    severity: Mapped[str] = mapped_column(
        "Severity",
        String(30),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(
        "Title",
        String(200),
        nullable=False,
    )
    message: Mapped[str] = mapped_column(
        "Message",
        Text,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        "Status",
        String(50),
        nullable=False,
        index=True,
    )
    entity_type: Mapped[str | None] = mapped_column(
        "EntityType",
        String(80),
        nullable=True,
    )
    entity_id: Mapped[str | None] = mapped_column(
        "EntityID",
        String(100),
        nullable=True,
    )
    source_reference: Mapped[str | None] = mapped_column(
        "SourceReference",
        String(200),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DateTime,
        nullable=False,
        default=utc_now,
        index=True,
    )
