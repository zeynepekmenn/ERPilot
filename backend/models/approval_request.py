from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class ApprovalRequest(Base):
    """Explicit SQL-backed approval work item."""

    __tablename__ = "ApprovalRequests"

    approval_request_id: Mapped[int] = mapped_column(
        "ApprovalRequestID",
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    request_key: Mapped[str] = mapped_column(
        "RequestKey",
        String(220),
        nullable=False,
        unique=True,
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
        String(80),
        nullable=False,
    )
    entity_id: Mapped[str] = mapped_column(
        "EntityID",
        String(100),
        nullable=False,
    )
    source_reference: Mapped[str | None] = mapped_column(
        "SourceReference",
        String(200),
        nullable=True,
    )
    amount: Mapped[Decimal | None] = mapped_column(
        "Amount",
        Numeric(14, 2),
        nullable=True,
    )
    currency: Mapped[str] = mapped_column(
        "Currency",
        String(10),
        nullable=False,
        default="TRY",
    )
    status: Mapped[str] = mapped_column(
        "Status",
        String(50),
        nullable=False,
        default="Pending",
        index=True,
    )
    reason: Mapped[str] = mapped_column(
        "Reason",
        Text,
        nullable=False,
    )
    requested_by: Mapped[str] = mapped_column(
        "RequestedBy",
        String(150),
        nullable=False,
        default="ERPilot",
    )
    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DateTime,
        nullable=False,
        default=utc_now,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        "ResolvedAt",
        DateTime,
        nullable=True,
    )
