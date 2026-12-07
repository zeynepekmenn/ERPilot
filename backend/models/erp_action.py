from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class ERPAction(Base):
    """Idempotent audit ledger for actual ERP mutations."""

    __tablename__ = "ERPActions"

    action_id: Mapped[int] = mapped_column(
        "ActionID",
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    action_key: Mapped[str] = mapped_column(
        "ActionKey",
        String(220),
        unique=True,
        nullable=False,
        index=True,
    )

    scenario_name: Mapped[str] = mapped_column(
        "ScenarioName",
        String(100),
        nullable=False,
    )

    action_name: Mapped[str] = mapped_column(
        "ActionName",
        String(150),
        nullable=False,
    )

    entity_type: Mapped[str] = mapped_column(
        "EntityType",
        String(50),
        nullable=False,
    )

    entity_id: Mapped[str | None] = mapped_column(
        "EntityID",
        String(100),
        nullable=True,
    )

    source_reference: Mapped[str | None] = mapped_column(
        "SourceReference",
        String(150),
        nullable=True,
    )

    status: Mapped[str] = mapped_column(
        "Status",
        String(50),
        nullable=False,
    )

    result_json: Mapped[str] = mapped_column(
        "ResultJSON",
        Text,
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DateTime,
        nullable=False,
        default=utc_now,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        "CompletedAt",
        DateTime,
        nullable=True,
    )
