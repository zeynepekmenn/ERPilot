import re
from typing import Any

PO_PATTERN = r"\bPO-[A-Z0-9]+(?:-[A-Z0-9]+)*\b"


def normalize_text(text: str) -> str:
    """
    Metindeki satır sonlarını, özel boşlukları ve fazla boşlukları temizler.
    """

    if not text:
        return ""

    text = text.replace("\r", " ")
    text = text.replace("\n", " ")
    text = text.replace("\xa0", " ")

    return re.sub(r"\s+", " ", text).strip()


def find_purchase_order(
    subject: str,
    body: str,
) -> str | None:
    """
    E-posta konusu veya gövdesindeki Purchase Order numarasını bulur.

    Kabul edilen örnekler:

    PO-2026-50
    PO-2026-4010
    PO-2026-00050
    PO-2026-123456
    """

    normalized_subject = normalize_text(subject)
    normalized_body = normalize_text(body)

    full_text = f"{normalized_subject} {normalized_body}"

    match = re.search(
        PO_PATTERN,
        full_text,
        re.IGNORECASE,
    )

    if not match:
        return None

    return match.group(0).upper()


def should_forward_to_ai(
    subject: str,
    body: str,
) -> dict[str, Any]:
    """
    Mailin SQL doğrulama aşamasına geçip geçmeyeceğine karar verir.

    Bu aşama yalnızca mailde Purchase Order numarasına benzeyen
    geçerli bir değer olup olmadığını kontrol eder.

    Purchase Order'ın veritabanında gerçekten bulunup bulunmadığı
    purchase_order_validator.py dosyasında ayrıca kontrol edilir.
    """

    purchase_order = find_purchase_order(
        subject,
        body,
    )

    if not purchase_order:
        return {
            "should_forward": False,
            "purchase_order": None,
            "reason": "No valid purchase order number detected",
        }

    return {
        "should_forward": True,
        "purchase_order": purchase_order,
        "reason": "Valid purchase order format detected",
    }


def print_filter_result(
    filter_result: dict[str, Any],
) -> None:
    """
    Mail filtre sonucunu terminale yazdırır.
    """

    print("\n" + "-" * 60)
    print("MAIL FILTER RESULT")
    print("-" * 60)

    print(
        f"Should Forward : "
        f"{filter_result['should_forward']}"
    )

    print(
        f"Purchase Order : "
        f"{filter_result['purchase_order']}"
    )

    print(
        f"Reason         : "
        f"{filter_result['reason']}"
    )

    print("-" * 60)
