import os
import re
from email import policy
from email.message import EmailMessage, Message
from email.parser import BytesParser
from email.utils import parseaddr

from dotenv import load_dotenv
from imapclient import IMAPClient

from backend.ai_engine.decision_engine import (
    make_decision,
    print_decision_result,
)
from backend.ai_engine.llm_email_parser import (
    LLMEmailParserError,
    parse_email_with_llm,
)
from backend.database.purchase_order_validator import (
    get_purchase_order_context,
    print_validation_result,
)
from backend.config import settings
from backend.database.database import SessionLocal
from backend.mail_listener.email_parser import (
    extract_email_information,
    print_structured_result,
)
from backend.mail_listener.mail_filter import (
    print_filter_result,
    should_forward_to_ai,
)
from backend.services.agent_execution_service import (
    save_agent_execution,
)
from backend.services.decision_log_service import (
    save_decision_log,
    was_decision_recently_recorded,
)
from backend.models.supplier_message import SupplierMessage
from backend.services.supplier_message_service import (
    receive_supplier_message,
    update_supplier_message,
)
from backend.tool_calling.tool_executor import execute_tool

load_dotenv()

EMAIL_ADDRESS = os.getenv("EMAIL_ADDRESS")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD")
IMAP_SERVER = os.getenv(
    "IMAP_SERVER",
    "imap.gmail.com",
)
IMAP_PORT = int(
    os.getenv(
        "IMAP_PORT",
        "993",
    )
)


def email_listener_is_configured() -> bool:
    return bool(EMAIL_ADDRESS and EMAIL_PASSWORD)


def get_email_body(
    message: Message,
) -> str:
    """
    E-postanın düz metin içeriğini döndürür.

    Düz metin bulunamazsa HTML içeriğini temizleyerek kullanır.
    Ek dosyaları dikkate almaz.
    """

    plain_text = ""
    html_text = ""

    parts = (
        message.walk()
        if message.is_multipart()
        else [message]
    )

    for part in parts:
        if (
            part.get_content_disposition()
            == "attachment"
        ):
            continue

        content_type = part.get_content_type()

        if content_type not in {
            "text/plain",
            "text/html",
        }:
            continue

        try:
            content = part.get_content()

        except (
            LookupError,
            UnicodeDecodeError,
        ):
            payload = (
                part.get_payload(
                    decode=True,
                )
                or b""
            )

            content = payload.decode(
                part.get_content_charset()
                or "utf-8",
                errors="replace",
            )

        if (
            content_type == "text/plain"
            and not plain_text
        ):
            plain_text = str(content)

        elif (
            content_type == "text/html"
            and not html_text
        ):
            html_text = str(content)

    if plain_text:
        return plain_text

    if html_text:
        return re.sub(
            r"<[^>]+>",
            " ",
            html_text,
        )

    return ""


def parse_supplier_email(
    subject: str,
    body: str,
) -> tuple[dict, str]:
    """
    E-postayı öncelikle Bulutistan LLM ile ayrıştırır.

    LLM çağrısı başarısız olursa Regex parser kullanılır.
    """

    try:
        information = parse_email_with_llm(
            subject,
            body,
        )

        return (
            information,
            "Bulutistan LLM",
        )

    except LLMEmailParserError as error:
        print(
            "\nBulutistan LLM parser "
            "başarısız oldu."
        )
        print(f"Hata: {error}")
        print(
            "Regex parser kullanılacak."
        )

    except Exception as error:
        print(
            "\nBeklenmeyen LLM parser "
            "hatası oluştu."
        )
        print(f"Hata: {error}")
        print(
            "Regex parser kullanılacak."
        )

    information = extract_email_information(
        subject,
        body,
    )

    return (
        information,
        "Regex Fallback",
    )


def verify_sender(
    sender: str,
    purchase_order_context: dict,
) -> tuple[bool, str, str]:
    """
    E-postayı gönderen adresi, ERP'de PO kaydına bağlı
    supplier_email değeriyle karşılaştırır.
    """

    sender_email = parseaddr(
        sender
    )[1].strip().lower()

    supplier_email = str(
        purchase_order_context.get(
            "supplier_email"
        )
        or ""
    ).strip().lower()

    sender_verified = bool(
        sender_email
        and supplier_email
        and sender_email == supplier_email
    )

    return (
        sender_verified,
        sender_email,
        supplier_email,
    )


def _update_message_record(
    supplier_message_id: int,
    *,
    status: str,
    purchase_order_number: str | None = None,
    event_type: str | None = None,
    parser_source: str | None = None,
    parsed_payload: dict | None = None,
    sender_verified: bool | None = None,
    error_message: str | None = None,
) -> None:
    db = SessionLocal()
    try:
        supplier_message = db.get(
            SupplierMessage,
            supplier_message_id,
        )
        if supplier_message is not None:
            update_supplier_message(
                supplier_message,
                status=status,
                purchase_order_number=purchase_order_number,
                event_type=event_type,
                parser_source=parser_source,
                parsed_payload=parsed_payload,
                sender_verified=sender_verified,
                error_message=error_message,
            )
            db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def process_email(
    message_id: int | str,
    message_data: bytes,
) -> bool:
    """
    Tek bir e-postayı işler.

    İşlem sırası:

    1. E-posta içeriğini okur.
    2. Purchase Order numarasını bulur.
    3. Purchase Order'ı ERP'de doğrular.
    4. Gönderen adresini doğrular.
    5. E-postayı LLM veya Regex ile ayrıştırır.
    6. Karar motorunu çalıştırır.
    7. ERP aracını çağırır.
    8. Karar ve yürütme kayıtlarını veritabanına kaydeder.
    """

    print("\n" + "#" * 60)
    print(
        f"MAIL PROCESSING STARTED - ID: "
        f"{message_id}"
    )
    print("#" * 60)

    message = BytesParser(
        policy=policy.default,
    ).parsebytes(
        message_data
    )

    sender = message.get(
        "From",
        "",
    )

    subject = message.get(
        "Subject",
        "(Konu yok)",
    )

    body = get_email_body(
        message
    )

    message_db = SessionLocal()
    try:
        supplier_message, message_replay = receive_supplier_message(
            message_db,
            message=message,
            imap_uid=message_id,
            subject=str(subject),
            body=body,
        )
        message_db.commit()
        supplier_message_id = supplier_message.supplier_message_id
        previous_message_status = supplier_message.processing_status
    except Exception:
        message_db.rollback()
        raise
    finally:
        message_db.close()

    if message_replay and previous_message_status in {
        "Processed",
        "PendingApproval",
        "AcceptedDelay",
        "RejectedDelay",
        "ApprovedAlternative",
        "NeedsReview",
        "Duplicate",
    }:
        print(
            f"\nMail ID {message_id} daha önce "
            f"{previous_message_status} durumunda işlendi."
        )
        return True

    filter_result = should_forward_to_ai(
        subject,
        body,
    )

    print_filter_result(
        filter_result,
    )

    if not filter_result["should_forward"]:
        print(
            "\nMail filtreyi geçemedi."
        )
        print(
            f"Mail ID {message_id} atlandı."
        )
        _update_message_record(
            supplier_message_id,
            status="Skipped",
            error_message=filter_result["reason"],
        )
        return True

    purchase_order = filter_result[
        "purchase_order"
    ]

    purchase_order_context = (
        get_purchase_order_context(
            purchase_order,
        )
    )

    exists = (
        purchase_order_context
        is not None
    )

    print_validation_result(
        purchase_order,
        exists,
    )

    if not exists:
        print(
            "\nPurchase Order ERP'de "
            "bulunamadı."
        )
        print(
            f"Mail ID {message_id} atlandı."
        )
        _update_message_record(
            supplier_message_id,
            status="Rejected",
            purchase_order_number=purchase_order,
            error_message="Purchase order was not found in ERP.",
        )
        return True

    information, parser_source = (
        parse_supplier_email(
            subject,
            body,
        )
    )

    information["purchase_order"] = (
        purchase_order_context[
            "order_number"
        ]
    )

    information["product"] = (
        purchase_order_context[
            "product_name"
        ]
    )

    information["supplier"] = (
        purchase_order_context[
            "supplier_name"
        ]
    )

    (
        sender_verified,
        sender_email,
        supplier_email,
    ) = verify_sender(
        sender,
        purchase_order_context,
    )

    print("\n" + "-" * 60)
    print("SENDER SECURITY CHECK")
    print("-" * 60)
    print(
        f"Sender Email      : "
        f"{sender_email or 'Not Found'}"
    )
    print(
        f"Expected Supplier : "
        f"{supplier_email or 'Not Found'}"
    )
    print(
        f"Sender Verified   : "
        f"{sender_verified}"
    )
    print("-" * 60)

    sender_warning = None
    if not sender_verified:
        sender_warning = (
            "Gönderen e-posta adresi PO'daki tedarikçi adresiyle "
            "eşleşmiyor. İş kararı otomatik reddedilmedi; insan "
            "incelemesine gönderildi."
        )
        print(
            "\nUYARI: Gönderen adresi, "
            "PO kaydındaki supplier_email "
            "ile eşleşmiyor."
        )
        if not settings.allow_unverified_supplier_review:
            print(
                f"Mail ID {message_id} insan incelemesi "
                "durumunda bekletildi."
            )
            _update_message_record(
                supplier_message_id,
                status="NeedsReview",
                purchase_order_number=purchase_order,
                event_type=str(
                    information.get("event_type") or "Unknown"
                ),
                parser_source=parser_source,
                parsed_payload=information,
                sender_verified=False,
                error_message=sender_warning,
            )
            return True

        print(
            "Mail güvenli insan-onayı akışına alınacak; PO üzerinde "
            "onay öncesi iş kararı uygulanmayacak."
        )

    _update_message_record(
        supplier_message_id,
        status="Parsed",
        purchase_order_number=(
            purchase_order_context["order_number"]
        ),
        event_type=str(information.get("event_type") or "Unknown"),
        parser_source=parser_source,
        parsed_payload=information,
        sender_verified=sender_verified,
        error_message=sender_warning,
    )

    print("\n" + "-" * 60)
    print(
        f"PARSER SOURCE: {parser_source}"
    )
    print("-" * 60)

    print_structured_result(
        sender,
        subject,
        information,
    )

    decision = make_decision(
        information,
    )

    print_decision_result(
        decision,
    )

    event_to_rule_type = {
        "SupplierDeliveryDelay": (
            "SupplierDelay"
        ),
        "SupplierPriceIncrease": (
            "PriceAnomaly"
        ),
        "SupplierQualityIssue": (
            "SupplierQualityIssue"
        ),
    }

    case = {
        **purchase_order_context,
        "rule_type": event_to_rule_type.get(
            decision.get(
                "event_type"
            ),
            decision.get(
                "event_type",
                "Unknown",
            ),
        ),
        "delay_days": decision.get(
            "delay_days"
        ),
        "historical_average": decision.get(
            "old_price"
        ),
        "latest_unit_cost": decision.get(
            "new_price"
        ),
        "increase_percentage": decision.get(
            "increase_percentage"
        ),
        "currency": decision.get("currency"),
        "effective_date": decision.get("effective_date"),
        "old_delivery_date": decision.get(
            "old_delivery_date"
        ),
        "new_delivery_date": decision.get(
            "new_delivery_date"
        ),
        "sender_email": sender_email,
        "sender_verified": sender_verified,
        "expected_supplier_email": supplier_email,
        "sender_verification_warning": sender_warning,
        "supplier_message_id": supplier_message_id,
        "source_reference": (
            f"SupplierMessage:{supplier_message_id}"
        ),
        "reason": decision.get(
            "reason"
        ),
    }

    if was_decision_recently_recorded(
        case,
        decision,
    ):
        print(
            "\nAynı PO ve aksiyon son 24 saat "
            "içinde kaydedildi."
        )
        print(
            "Yinelenen karar ve ERP aksiyonu "
            "atlandı."
        )
        _update_message_record(
            supplier_message_id,
            status="Duplicate",
            purchase_order_number=purchase_order,
            event_type=str(decision.get("event_type") or "Unknown"),
            parser_source=parser_source,
            parsed_payload=information,
            sender_verified=sender_verified,
            error_message=sender_warning,
        )
        return True

    tool_result = execute_tool(
        case,
        decision,
    )

    decision_log = save_decision_log(
        case,
        decision,
        tool_result,
    )

    if decision_log is None:
        print(
            "\nMail kararı DecisionLogs "
            "tablosuna kaydedilemedi."
        )
        _update_message_record(
            supplier_message_id,
            status="Failed",
            error_message="DecisionLog could not be saved.",
        )
        return False

    execution = save_agent_execution(
        decision_log_id=(
            decision_log.decision_log_id
        ),
        decision=decision,
        tool_result=tool_result,
    )

    if execution is None:
        print(
            "\nMail aksiyonu AgentExecutions "
            "tablosuna kaydedilemedi."
        )
        _update_message_record(
            supplier_message_id,
            status="Failed",
            error_message="AgentExecution could not be saved.",
        )
        return False

    if (
        tool_result.get(
            "execution_status"
        )
        == "Failed"
    ):
        print(
            f"\nMail ID {message_id} kaydedildi "
            "ancak ERP aksiyonu başarısız oldu."
        )
        print(
            "Yeniden denenebilmesi için e-posta "
            "okunmadı olarak bırakılacak."
        )
        _update_message_record(
            supplier_message_id,
            status="Failed",
            error_message=str(tool_result.get("tool_result")),
        )
        return False

    print(
        f"\nMail ID {message_id} başarıyla "
        "işlendi ve kaydedildi."
    )

    message_status = (
        "PendingApproval"
        if tool_result.get("execution_status") == "PendingApproval"
        else "Processed"
    )
    _update_message_record(
        supplier_message_id,
        status=message_status,
        purchase_order_number=purchase_order,
        event_type=str(decision.get("event_type") or "Unknown"),
        parser_source=parser_source,
        parsed_payload=information,
        sender_verified=sender_verified,
        error_message=sender_warning,
    )

    return True


def reprocess_supplier_message(supplier_message_id: int) -> bool:
    """Re-run a stored supplier message through the current rules.

    This is primarily used to recover messages that an older version marked
    Rejected before a human could review them. The original Message-ID/IMAP UID
    is preserved so the existing SupplierMessages row is updated rather than
    duplicated.
    """

    db = SessionLocal()
    try:
        stored = db.get(SupplierMessage, int(supplier_message_id))
        if stored is None:
            raise ValueError("Gelen tedarikçi maili bulunamadı.")
        snapshot = {
            "imap_uid": stored.imap_uid,
            "internet_message_id": stored.internet_message_id,
            "sender_email": stored.sender_email,
            "recipient_email": stored.recipient_email,
            "subject": stored.subject,
            "body_text": stored.body_text,
        }
    finally:
        db.close()

    message = EmailMessage()
    message["From"] = snapshot["sender_email"] or "unknown@example.invalid"
    message["To"] = snapshot["recipient_email"] or EMAIL_ADDRESS or "procurement@example.invalid"
    message["Subject"] = snapshot["subject"]
    if snapshot["internet_message_id"]:
        message["Message-ID"] = snapshot["internet_message_id"]
    message.set_content(snapshot["body_text"])
    replay_id = snapshot["imap_uid"] or str(supplier_message_id)
    return process_email(replay_id, message.as_bytes())


def read_unread_emails() -> None:
    """
    Gmail gelen kutusundaki bütün okunmamış
    e-postaları işler.
    """

    if not email_listener_is_configured():
        print(
            "HATA: .env dosyasındaki "
            "e-posta bilgileri eksik."
        )
        return

    try:
        print(
            "Gmail'e bağlanılıyor..."
        )

        with IMAPClient(
            IMAP_SERVER,
            port=IMAP_PORT,
            ssl=True,
        ) as client:
            client.login(
                EMAIL_ADDRESS,
                EMAIL_PASSWORD,
            )

            client.select_folder(
                "INBOX",
                readonly=False,
            )

            message_ids = client.search(
                ["UNSEEN"],
            )

            if not message_ids:
                print(
                    "Okunmamış e-posta bulunamadı."
                )
                return

            print(
                f"{len(message_ids)} adet "
                f"okunmamış e-posta bulundu."
            )

            raw_messages = client.fetch(
                message_ids,
                ["BODY[]"],
            )

            for message_id in message_ids:
                try:
                    message_data = raw_messages[
                        message_id
                    ][b"BODY[]"]

                    processed = process_email(
                        message_id,
                        message_data,
                    )

                    if processed:
                        client.add_flags(
                            message_id,
                            ["\\Seen"],
                        )

                except Exception as email_error:
                    print(
                        "\nMail işlenirken "
                        "hata oluştu."
                    )
                    print(
                        f"Mail ID: {message_id}"
                    )
                    print(
                        f"Hata: {email_error}"
                    )

            print("\n" + "=" * 60)
            print(
                "TÜM OKUNMAMIŞ MAİLLER İŞLENDİ"
            )
            print("=" * 60)

    except Exception as error:
        print(
            "\nİşlem başarısız."
        )
        print(
            f"Hata: {error}"
        )


if __name__ == "__main__":
    read_unread_emails()
