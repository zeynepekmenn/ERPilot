from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class OutboundEmail(Base):
    """SQL outbox record for an e-mail produced by an ERP decision."""

    __tablename__ = "OutboundEmails"

    outbound_email_id: Mapped[int] = mapped_column(
        "OutboundEmailID",
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    related_entity_type: Mapped[str] = mapped_column(
        "RelatedEntityType",
        String(80),
        nullable=False,
        index=True,
    )
    related_entity_id: Mapped[int] = mapped_column(
        "RelatedEntityID",
        Integer,
        nullable=False,
        index=True,
    )
    source_reference: Mapped[str] = mapped_column(
        "SourceReference",
        String(200),
        nullable=False,
        index=True,
    )
    recipient_email: Mapped[str | None] = mapped_column(
        "RecipientEmail",
        String(255),
        nullable=True,
    )
    subject: Mapped[str] = mapped_column(
        "Subject",
        String(500),
        nullable=False,
    )
    body_text: Mapped[str] = mapped_column(
        "BodyText",
        Text,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        "Status",
        String(50),
        nullable=False,
        default="Pending",
        index=True,
    )
    attempt_count: Mapped[int] = mapped_column(
        "AttemptCount",
        Integer,
        nullable=False,
        default=0,
    )
    last_error: Mapped[str | None] = mapped_column(
        "LastError",
        Text,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DateTime,
        nullable=False,
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        "UpdatedAt",
        DateTime,
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )
    sent_at: Mapped[datetime | None] = mapped_column(
        "SentAt",
        DateTime,
        nullable=True,
    )
