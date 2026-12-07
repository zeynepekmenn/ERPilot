from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class AgentMessage(Base):
    __tablename__ = "AgentMessages"

    message_id: Mapped[int] = mapped_column(
        "MessageID",
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    execution_id: Mapped[int] = mapped_column(
        "ExecutionID",
        Integer,
        ForeignKey("AgentExecutions.ExecutionID"),
        nullable=False,
    )

    role: Mapped[str] = mapped_column(
        "Role",
        String(30),
        nullable=False,
        default="assistant",
    )

    message_type: Mapped[str] = mapped_column(
        "MessageType",
        String(50),
        nullable=False,
        default="AgentBrief",
    )

    content: Mapped[str] = mapped_column(
        "Content",
        Text,
        nullable=False,
    )

    short_summary: Mapped[str | None] = mapped_column(
        "ShortSummary",
        String(500),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DateTime,
        nullable=False,
        default=utc_now,
    )