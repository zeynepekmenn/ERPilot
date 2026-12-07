import hashlib
import json
from email.message import Message
from email.utils import parseaddr
from typing import Any

from sqlalchemy.orm import Session

from backend.models.base import utc_now
from backend.models.supplier_message import SupplierMessage
from backend.services.audit_service import json_payload


def build_message_key(
    *,
    message: Message,
    imap_uid: int | str,
    sender_email: str,
    subject: str,
    body: str,
) -> str:
    internet_message_id = str(message.get("Message-ID") or "").strip()
    if internet_message_id:
        raw = f"message-id:{internet_message_id.lower()}"
    else:
        raw = (
            f"imap:{imap_uid}|from:{sender_email.lower()}|"
            f"subject:{subject}|body:{body}"
        )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def receive_supplier_message(
    db: Session,
    *,
    message: Message,
    imap_uid: int | str,
    subject: str,
    body: str,
) -> tuple[SupplierMessage, bool]:
    sender_email = parseaddr(str(message.get("From") or ""))[1].lower()
    recipient_email = parseaddr(str(message.get("To") or ""))[1].lower()
    key = build_message_key(
        message=message,
        imap_uid=imap_uid,
        sender_email=sender_email,
        subject=subject,
        body=body,
    )
    existing = (
        db.query(SupplierMessage)
        .filter(SupplierMessage.message_key == key)
        .first()
    )
    if existing is not None:
        return existing, True

    supplier_message = SupplierMessage(
        message_key=key,
        imap_uid=str(imap_uid),
        internet_message_id=(
            str(message.get("Message-ID") or "").strip() or None
        ),
        sender_email=sender_email or None,
        recipient_email=recipient_email or None,
        subject=subject[:500],
        body_text=body,
        processing_status="Received",
    )
    db.add(supplier_message)
    db.flush()
    return supplier_message, False


def update_supplier_message(
    supplier_message: SupplierMessage,
    *,
    status: str,
    purchase_order_number: str | None = None,
    event_type: str | None = None,
    parser_source: str | None = None,
    parsed_payload: dict[str, Any] | None = None,
    sender_verified: bool | None = None,
    error_message: str | None = None,
) -> None:
    supplier_message.processing_status = status[:50]
    if purchase_order_number is not None:
        supplier_message.purchase_order_number = (
            purchase_order_number[:50]
        )
    if event_type is not None:
        supplier_message.event_type = event_type[:100]
    if parser_source is not None:
        supplier_message.parser_source = parser_source[:80]
    if parsed_payload is not None:
        supplier_message.parsed_payload_json = json_payload(
            parsed_payload
        )
    if sender_verified is not None:
        supplier_message.sender_verified = sender_verified
    supplier_message.error_message = error_message
    if status in {
        "Processed",
        "PendingApproval",
        "NeedsReview",
        "AcceptedDelay",
        "RejectedDelay",
        "ApprovedAlternative",
        "AcceptedPrice",
        "RejectedPrice",
        "Rejected",
        "Skipped",
        "Failed",
        "Duplicate",
    }:
        supplier_message.processed_at = utc_now()


def parsed_payload(supplier_message: SupplierMessage) -> dict[str, Any]:
    if not supplier_message.parsed_payload_json:
        return {}
    try:
        value = json.loads(supplier_message.parsed_payload_json)
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}
