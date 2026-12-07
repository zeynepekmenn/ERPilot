import re
from typing import Any

NOT_FOUND = "Not found"


def normalize_text(text: str) -> str:
    """
    Mail içeriğindeki satır sonlarını ve gereksiz boşlukları
    daha tutarlı hale getirir.
    """

    if not text:
        return ""

    normalized = text.replace("\r\n", "\n")
    normalized = normalized.replace("\r", "\n")

    normalized = re.sub(
        r"[ \t]+",
        " ",
        normalized,
    )

    normalized = re.sub(
        r"\n{3,}",
        "\n\n",
        normalized,
    )

    return normalized.strip()


def clean_value(value: str | None) -> str:
    """
    Regex ile bulunan değeri temizler.
    """

    if not value:
        return NOT_FOUND

    cleaned = value.strip()

    cleaned = re.sub(
        r"\s+",
        " ",
        cleaned,
    )

    cleaned = cleaned.strip(
        " \n\t:-"
    )

    if not cleaned:
        return NOT_FOUND

    return cleaned


def extract_first_match(
    text: str,
    patterns: list[str],
    flags: int = re.IGNORECASE | re.MULTILINE,
) -> str:
    """
    Verilen regex listesinde eşleşen ilk değeri döndürür.
    """

    for pattern in patterns:
        match = re.search(
            pattern,
            text,
            flags,
        )

        if match:
            return clean_value(
                match.group(1)
            )

    return NOT_FOUND


def extract_purchase_order(
    subject: str,
    body: str,
) -> str:
    """
    Subject veya body içinden Purchase Order numarasını çıkarır.
    """

    combined_text = f"{subject}\n{body}"

    match = re.search(
        r"\bPO-\d{4}-\d{1,10}\b",
        combined_text,
        re.IGNORECASE,
    )

    if not match:
        return NOT_FOUND

    return match.group(0).upper()


def detect_event_type(
    subject: str,
    body: str,
) -> str:
    """
    Mail konusuna ve gövdesine göre supplier event tipini belirler.
    """

    combined_text = (
        f"{subject}\n{body}"
    ).lower()

    price_keywords = (
        "price increase",
        "price change",
        "pricing update",
        "price adjustment",
        "unit price",
        "new price",
        "old price",
        "fiyat artışı",
        "fiyat güncellemesi",
        "birim fiyat",
        "yeni fiyat",
        "eski fiyat",
    )

    quality_keywords = (
        "quality issue",
        "quality problem",
        "defective",
        "defect",
        "damaged",
        "failure",
        "faulty",
    )

    delay_keywords = (
        "delivery delay",
        "shipment delay",
        "delayed delivery",
        "postponed delivery",
        "new delivery date",
        "old delivery date",
        "teslimat gecikmesi",
        "teslimat tarihi güncellemesi",
        "yeni teslimat tarihi",
        "eski teslimat tarihi",
        "teslimat gecikecektir",
    )

    if any(
        keyword in combined_text
        for keyword in price_keywords
    ):
        return "SupplierPriceIncrease"

    if any(
        keyword in combined_text
        for keyword in quality_keywords
    ):
        return "SupplierQualityIssue"

    if any(
        keyword in combined_text
        for keyword in delay_keywords
    ):
        return "SupplierDeliveryDelay"

    return "Unknown"


def extract_product(
    body: str,
) -> str:
    """
    Product alanını bir sonraki bilinen alan başlayana kadar okur.
    """

    patterns = [
        (
            r"^\s*Product\s*:\s*(.+?)"
            r"(?=\n\s*(?:Quantity|Affected Quantity|Old Price|"
            r"New Price|Currency|Effective Date|Old Delivery Date|"
            r"New Delivery Date|Issue|Supplier|Purchase Order)\s*:|\Z)"
        ),
        r"^\s*Ürün\s*:\s*([^\n]+)",
        (
            r"\bProduct\s*:\s*(.+?)"
            r"(?=\s+(?:Quantity|Affected Quantity|Old Price|"
            r"New Price|Currency|Effective Date|Old Delivery Date|"
            r"New Delivery Date|Issue|Supplier|Purchase Order)\s*:|\Z)"
        ),
    ]

    return extract_first_match(
        body,
        patterns,
        flags=(
            re.IGNORECASE
            | re.MULTILINE
            | re.DOTALL
        ),
    )


def extract_supplier(
    body: str,
) -> str:
    """
    Supplier alanını yalnızca ilgili satırdan çıkarır.
    İmza veya sonraki paragrafın supplier adına eklenmesini önler.
    """

    patterns = [
        r"^\s*Supplier\s*:\s*([^\n]+)",
        r"^\s*Tedarikçi\s*:\s*([^\n]+)",
        (
            r"\bSupplier\s*:\s*(.+?)"
            r"(?=\n\s*\n|"
            r"\n\s*(?:Best regards|Kind regards|Regards|Sincerely|"
            r"Thank you|We sincerely|We apologize)|\Z)"
        ),
    ]

    supplier = extract_first_match(
        body,
        patterns,
        flags=(
            re.IGNORECASE
            | re.MULTILINE
            | re.DOTALL
        ),
    )

    if supplier != NOT_FOUND:
        supplier = re.split(
            r"\b(?:Best regards|Kind regards|Regards|Sincerely|"
            r"Thank you|We sincerely|We apologize)\b",
            supplier,
            maxsplit=1,
            flags=re.IGNORECASE,
        )[0]

        return clean_value(
            supplier
        )

    signature_patterns = [
        (
            r"(?:Best regards|Kind regards|Regards|Sincerely)"
            r"\s*,?\s*\n+\s*([^\n]+)"
        ),
    ]

    return extract_first_match(
        body,
        signature_patterns,
        flags=(
            re.IGNORECASE
            | re.MULTILINE
        ),
    )


def extract_quantity(
    body: str,
) -> int | str:
    """
    Quantity alanını integer olarak çıkarır.
    """

    quantity_text = extract_first_match(
        body,
        [
            r"^\s*Quantity\s*:\s*(\d+)\b",
            r"\bQuantity\s*:\s*(\d+)\b",
            (
                r"^\s*(?:Sipariş\s+Miktarı|Miktar)"
                r"\s*:\s*(\d+)\b"
            ),
        ],
    )

    if quantity_text == NOT_FOUND:
        return NOT_FOUND

    try:
        return int(quantity_text)

    except ValueError:
        return NOT_FOUND


def extract_affected_quantity(
    body: str,
) -> int | str:
    """
    Affected Quantity alanını integer olarak çıkarır.
    """

    quantity_text = extract_first_match(
        body,
        [
            r"^\s*Affected\s+Quantity\s*:\s*(\d+)\b",
            r"\bAffected\s+Quantity\s*:\s*(\d+)\b",
        ],
    )

    if quantity_text == NOT_FOUND:
        return NOT_FOUND

    try:
        return int(quantity_text)

    except ValueError:
        return NOT_FOUND


def extract_old_price(
    body: str,
) -> float | int | str:
    """
    Old Price alanını çıkarır.
    """

    value = extract_first_match(
        body,
        [
            (
                r"^\s*Old\s+Price\s*:\s*"
                r"([0-9]+(?:[.,][0-9]+)?)"
            ),
            (
                r"\bOld\s+Price\s*:\s*"
                r"([0-9]+(?:[.,][0-9]+)?)"
            ),
            (
                r"^\s*(?:Eski|Mevcut)\s+(?:Birim\s+)?Fiyat\s*:\s*"
                r"([0-9]+(?:[.,][0-9]+)?)"
            ),
        ],
    )

    return parse_number(
        value
    )


def extract_new_price(
    body: str,
) -> float | int | str:
    """
    New Price alanını çıkarır.
    """

    value = extract_first_match(
        body,
        [
            (
                r"^\s*New\s+Price\s*:\s*"
                r"([0-9]+(?:[.,][0-9]+)?)"
            ),
            (
                r"\bNew\s+Price\s*:\s*"
                r"([0-9]+(?:[.,][0-9]+)?)"
            ),
            (
                r"^\s*(?:Yeni|Önerilen)\s+(?:Birim\s+)?Fiyat\s*:\s*"
                r"([0-9]+(?:[.,][0-9]+)?)"
            ),
        ],
    )

    return parse_number(
        value
    )


def parse_number(
    value: str,
) -> float | int | str:
    """
    String sayıyı int veya float'a dönüştürür.
    """

    if value == NOT_FOUND:
        return NOT_FOUND

    normalized = value.replace(
        ",",
        ".",
    )

    try:
        number = float(normalized)

    except ValueError:
        return NOT_FOUND

    if number.is_integer():
        return int(number)

    return number


def extract_currency(
    body: str,
) -> str:
    """
    Currency alanını çıkarır.
    """

    return extract_first_match(
        body,
        [
            r"^\s*Currency\s*:\s*([A-Za-z]{3})\b",
            r"\bCurrency\s*:\s*([A-Za-z]{3})\b",
            r"^\s*Para\s+Birimi\s*:\s*([A-Za-z]{3})\b",
        ],
    ).upper()


def extract_effective_date(
    body: str,
) -> str:
    """
    Effective Date alanını çıkarır.
    """

    return extract_first_match(
        body,
        [
            r"^\s*Effective\s+Date\s*:\s*([^\n]+)",
            (
                r"\bEffective\s+Date\s*:\s*(.+?)"
                r"(?=\n|\Z)"
            ),
            r"^\s*(?:Geçerlilik|Yürürlük)\s+Tarihi\s*:\s*([^\n]+)",
        ],
    )


def extract_old_delivery_date(
    body: str,
) -> str:
    """
    Old Delivery Date alanını çıkarır.
    """

    return extract_first_match(
        body,
        [
            r"^\s*Old\s+Delivery\s+Date\s*:\s*([^\n]+)",
            (
                r"^\s*(?:Planlanan\s+)?Eski\s+Teslimat\s+"
                r"Tarihi\s*:\s*([^\n]+)"
            ),
            (
                r"\bOld\s+Delivery\s+Date\s*:\s*(.+?)"
                r"(?=\n|\Z)"
            ),
        ],
    )


def extract_new_delivery_date(
    body: str,
) -> str:
    """
    New Delivery Date alanını çıkarır.
    """

    return extract_first_match(
        body,
        [
            r"^\s*New\s+Delivery\s+Date\s*:\s*([^\n]+)",
            (
                r"^\s*(?:Kesin\s+)?Yeni\s+Teslimat\s+"
                r"Tarihi\s*:\s*([^\n]+)"
            ),
            (
                r"\bNew\s+Delivery\s+Date\s*:\s*(.+?)"
                r"(?=\n|\Z)"
            ),
        ],
    )


def extract_issue(
    body: str,
) -> str:
    """
    Issue alanını çıkarır.
    """

    patterns = [
        (
            r"^\s*Issue\s*:\s*(.+?)"
            r"(?=\n\s*(?:Supplier|Purchase Order|Product|"
            r"Affected Quantity)\s*:|\n\s*\n|\Z)"
        ),
        (
            r"\bIssue\s*:\s*(.+?)"
            r"(?=\s+Supplier\s*:|\n\s*\n|\Z)"
        ),
    ]

    return extract_first_match(
        body,
        patterns,
        flags=(
            re.IGNORECASE
            | re.MULTILINE
            | re.DOTALL
        ),
    )


def extract_email_information(
    subject: str,
    body: str,
) -> dict[str, Any]:
    """
    Supplier mailini structured dictionary haline getirir.
    """

    normalized_subject = normalize_text(
        subject
    )

    normalized_body = normalize_text(
        body
    )

    event_type = detect_event_type(
        normalized_subject,
        normalized_body,
    )

    information: dict[str, Any] = {
        "event_type": event_type,
        "purchase_order": extract_purchase_order(
            normalized_subject,
            normalized_body,
        ),
        "product": extract_product(
            normalized_body,
        ),
        "supplier": extract_supplier(
            normalized_body,
        ),
    }

    if event_type == "SupplierPriceIncrease":
        information.update(
            {
                "old_price": extract_old_price(
                    normalized_body
                ),
                "new_price": extract_new_price(
                    normalized_body
                ),
                "currency": extract_currency(
                    normalized_body
                ),
                "effective_date": extract_effective_date(
                    normalized_body
                ),
            }
        )

    elif event_type == "SupplierQualityIssue":
        information.update(
            {
                "affected_quantity": extract_affected_quantity(
                    normalized_body
                ),
                "issue": extract_issue(
                    normalized_body
                ),
            }
        )

    elif event_type == "SupplierDeliveryDelay":
        information.update(
            {
                "quantity": extract_quantity(
                    normalized_body
                ),
                "old_delivery_date": extract_old_delivery_date(
                    normalized_body
                ),
                "new_delivery_date": extract_new_delivery_date(
                    normalized_body
                ),
            }
        )

    return information


def print_structured_result(
    sender: Any,
    subject: str,
    information: dict[str, Any],
) -> None:
    """
    Parser sonucunu terminalde gösterir.
    """

    print("\n" + "=" * 60)
    print("SUPPLIER EMAIL DETECTED")
    print("=" * 60)

    print(
        f"Sender            : {sender}"
    )
    print(
        f"Subject           : {subject}"
    )
    print(
        f"Event Type        : "
        f"{information.get('event_type', NOT_FOUND)}"
    )
    print(
        f"Purchase Order    : "
        f"{information.get('purchase_order', NOT_FOUND)}"
    )
    print(
        f"Product           : "
        f"{information.get('product', NOT_FOUND)}"
    )

    event_type = information.get(
        "event_type"
    )

    if event_type == "SupplierPriceIncrease":
        print(
            f"Old Price         : "
            f"{information.get('old_price', NOT_FOUND)}"
        )
        print(
            f"New Price         : "
            f"{information.get('new_price', NOT_FOUND)}"
        )
        print(
            f"Currency          : "
            f"{information.get('currency', NOT_FOUND)}"
        )
        print(
            f"Effective Date    : "
            f"{information.get('effective_date', NOT_FOUND)}"
        )

    elif event_type == "SupplierQualityIssue":
        print(
            f"Affected Quantity : "
            f"{information.get('affected_quantity', NOT_FOUND)}"
        )
        print(
            f"Issue             : "
            f"{information.get('issue', NOT_FOUND)}"
        )

    elif event_type == "SupplierDeliveryDelay":
        print(
            f"Quantity          : "
            f"{information.get('quantity', NOT_FOUND)}"
        )
        print(
            f"Old Delivery Date : "
            f"{information.get('old_delivery_date', NOT_FOUND)}"
        )
        print(
            f"New Delivery Date : "
            f"{information.get('new_delivery_date', NOT_FOUND)}"
        )

    print(
        f"Supplier          : "
        f"{information.get('supplier', NOT_FOUND)}"
    )

    print("=" * 60)
    print(
        "Status            : Ready for ERP validation"
    )
    print("=" * 60)
