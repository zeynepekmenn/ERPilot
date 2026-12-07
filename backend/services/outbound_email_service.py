"""Outbound supplier purchase-order email delivery."""

import smtplib
from email.message import EmailMessage
from typing import Any

from backend.config import settings


def compose_purchase_order_email(
    *,
    recipient: str | None,
    supplier_name: str,
    order_number: str,
    product_name: str,
    quantity: int,
    unit_cost: Any,
    total_amount: Any,
    expected_delivery_date: str,
) -> EmailMessage:
    username = (settings.smtp_username or settings.email_address or "").strip()
    recipient_address = str(recipient or "").strip()
    message = EmailMessage()
    message["From"] = username or "ERPilot"
    message["To"] = recipient_address
    message["Subject"] = f"Yeni Satın Alma Siparişi - {order_number}"
    message.set_content(
        "\n".join(
            [
                f"Merhaba {supplier_name} Yetkilisi,",
                "",
                "ERPilot üzerinden yeni bir satın alma siparişi oluşturulmuştur.",
                "",
                f"Sipariş numarası: {order_number}",
                f"Ürün: {product_name}",
                f"Miktar: {quantity} adet",
                f"Birim maliyet: {unit_cost} TRY",
                f"Toplam tutar: {total_amount} TRY",
                f"Beklenen teslimat tarihi: {expected_delivery_date}",
                "",
                "Siparişin alındığını ve teslimat planını teyit etmenizi rica ederiz.",
                "",
                "Saygılarımızla,",
                "ERPilot Satın Alma Ekibi",
            ]
        )
    )

    return message


def send_purchase_order_email(
    *,
    recipient: str | None,
    supplier_name: str,
    order_number: str,
    product_name: str,
    quantity: int,
    unit_cost: Any,
    total_amount: Any,
    expected_delivery_date: str,
) -> dict[str, Any]:
    """Send one PO e-mail and return an auditable delivery result."""

    username = (settings.smtp_username or settings.email_address or "").strip()
    password = (settings.smtp_password or settings.email_password or "").strip()
    recipient_address = str(recipient or "").strip()
    if not recipient_address:
        return {
            "status": "NotConfigured",
            "recipient": None,
            "message": "Seçilen tedarikçinin e-posta adresi kayıtlı değil.",
        }
    if not username or not password:
        return {
            "status": "NotConfigured",
            "recipient": recipient_address,
            "message": "SMTP kullanıcı adı veya parolası yapılandırılmamış.",
        }

    message = compose_purchase_order_email(
        recipient=recipient_address,
        supplier_name=supplier_name,
        order_number=order_number,
        product_name=product_name,
        quantity=quantity,
        unit_cost=unit_cost,
        total_amount=total_amount,
        expected_delivery_date=expected_delivery_date,
    )

    with smtplib.SMTP(settings.smtp_host, int(settings.smtp_port), timeout=20) as smtp:
        smtp.ehlo()
        if settings.smtp_use_tls:
            smtp.starttls()
            smtp.ehlo()
        smtp.login(username, password)
        smtp.send_message(message)

    return {
        "status": "Sent",
        "recipient": recipient_address,
        "subject": str(message["Subject"]),
        "message": "Satın alma siparişi tedarikçiye e-posta ile gönderildi.",
    }
