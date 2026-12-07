from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class SupplierMessage(Base):
    """Auditable supplier email, including rejected and failed messages."""

    __tablename__ = "SupplierMessages"

    supplier_message_id: Mapped[int] = mapped_column(
        "SupplierMessageID",
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    message_key: Mapped[str] = mapped_column(
        "MessageKey",
        String(160),
        nullable=False,
        unique=True,
        index=True,
    )
    imap_uid: Mapped[str | None] = mapped_column(
        "IMAPUID",
        String(80),
        nullable=True,
    )
    internet_message_id: Mapped[str | None] = mapped_column(
        "InternetMessageID",
        String(255),
        nullable=True,
    )
    sender_email: Mapped[str | None] = mapped_column(
        "SenderEmail",
        String(255),
        nullable=True,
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
    purchase_order_number: Mapped[str | None] = mapped_column(
        "PurchaseOrderNumber",
        String(50),
        nullable=True,
        index=True,
    )
    event_type: Mapped[str | None] = mapped_column(
        "EventType",
        String(100),
        nullable=True,
    )
    parser_source: Mapped[str | None] = mapped_column(
        "ParserSource",
        String(80),
        nullable=True,
    )
    parsed_payload_json: Mapped[str | None] = mapped_column(
        "ParsedPayloadJSON",
        Text,
        nullable=True,
    )
    sender_verified: Mapped[bool] = mapped_column(
        "SenderVerified",
        Boolean,
        nullable=False,
        default=False,
    )
    processing_status: Mapped[str] = mapped_column(
        "ProcessingStatus",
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
