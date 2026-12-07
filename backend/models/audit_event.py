from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class AuditEvent(Base):
    """Append-only before/after ledger for operational database changes."""

    __tablename__ = "AuditEvents"

    audit_event_id: Mapped[int] = mapped_column(
        "AuditEventID",
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    correlation_id: Mapped[str] = mapped_column(
        "CorrelationID",
        String(64),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(
        "EventType",
        String(100),
        nullable=False,
        index=True,
    )
    entity_type: Mapped[str] = mapped_column(
        "EntityType",
        String(80),
        nullable=False,
    )
    entity_id: Mapped[str | None] = mapped_column(
        "EntityID",
        String(100),
        nullable=True,
    )
    operation: Mapped[str] = mapped_column(
        "Operation",
        String(50),
        nullable=False,
    )
    actor: Mapped[str] = mapped_column(
        "Actor",
        String(150),
        nullable=False,
    )
    source: Mapped[str] = mapped_column(
        "Source",
        String(80),
        nullable=False,
    )
    source_reference: Mapped[str | None] = mapped_column(
        "SourceReference",
        String(200),
        nullable=True,
    )
    before_json: Mapped[str | None] = mapped_column(
        "BeforeJSON",
        Text,
        nullable=True,
    )
    after_json: Mapped[str | None] = mapped_column(
        "AfterJSON",
        Text,
        nullable=True,
    )
    metadata_json: Mapped[str | None] = mapped_column(
        "MetadataJSON",
        Text,
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DateTime,
        nullable=False,
        default=utc_now,
        index=True,
    )
