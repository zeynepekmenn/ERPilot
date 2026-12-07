from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class InboundEvent(Base):
    """Durable record of a business event received from an external source."""

    __tablename__ = "InboundEvents"

    inbound_event_id: Mapped[int] = mapped_column(
        "InboundEventID",
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    idempotency_key: Mapped[str] = mapped_column(
        "IdempotencyKey",
        String(160),
        nullable=False,
        unique=True,
        index=True,
    )
    source_type: Mapped[str] = mapped_column(
        "SourceType",
        String(80),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(
        "EventType",
        String(100),
        nullable=False,
        index=True,
    )
    source_reference: Mapped[str | None] = mapped_column(
        "SourceReference",
        String(200),
        nullable=True,
    )
    payload_json: Mapped[str] = mapped_column(
        "PayloadJSON",
        Text,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        "Status",
        String(50),
        nullable=False,
        default="Received",
    )
    error_message: Mapped[str | None] = mapped_column(
        "ErrorMessage",
        Text,
        nullable=True,
    )
    received_at: Mapped[datetime] = mapped_column(
        "ReceivedAt",
        DateTime,
        nullable=False,
        default=utc_now,
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        "ProcessedAt",
        DateTime,
        nullable=True,
    )
