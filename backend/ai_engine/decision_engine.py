from datetime import UTC, datetime
from typing import Any

NOT_FOUND = "Not found"


def clamp(
    value: float,
    minimum: float,
    maximum: float,
) -> float:
    return max(
        minimum,
        min(value, maximum),
    )


def is_missing(
    value: Any,
) -> bool:
    if value is None:
        return True

    if isinstance(value, str):
        normalized = value.strip().lower()

        return normalized in {
            "",
            "not found",
            "none",
            "null",
            "unknown",
        }

    return False


def safe_int(
    value: Any,
    default: int = 0,
) -> int:
    """
    Parser'dan gelen değeri güvenli şekilde integer'a çevirir.
    """

    if is_missing(value):
        return default

    try:
        return int(
            float(str(value).replace(",", "."))
        )

    except (TypeError, ValueError):
        return default


def safe_float(
    value: Any,
    default: float = 0.0,
) -> float:
    """
    Parser'dan gelen değeri güvenli şekilde float'a çevirir.
    """

    if is_missing(value):
        return default

    try:
        return float(
            str(value).replace(",", ".")
        )

    except (TypeError, ValueError):
        return default


def parse_email_date(
    value: Any,
) -> datetime | None:
    """
    Farklı tarih formatlarını güvenli şekilde parse eder.
    """

    if is_missing(value):
        return None

    date_value = str(value).strip()

    supported_formats = [
        "%B %d, %Y",
        "%b %d, %Y",
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%m/%d/%Y",
    ]

    for date_format in supported_formats:
        try:
            parsed_date = datetime.strptime(
                date_value,
                date_format,
            ).replace(tzinfo=UTC)

            return parsed_date.replace(tzinfo=None)

        except ValueError:
            continue

    return None


def calculate_date_difference(
    old_date: Any,
    new_date: Any,
) -> int | None:
    parsed_old_date = parse_email_date(
        old_date
    )

    parsed_new_date = parse_email_date(
        new_date
    )

    if not parsed_old_date or not parsed_new_date:
        return None

    return (
        parsed_new_date - parsed_old_date
    ).days


def calculate_price_increase_percentage(
    old_price: Any,
    new_price: Any,
) -> float | None:
    if is_missing(old_price) or is_missing(new_price):
        return None

    old_price_number = safe_float(
        old_price,
        default=-1,
    )

    new_price_number = safe_float(
        new_price,
        default=-1,
    )

    if old_price_number <= 0 or new_price_number < 0:
        return None

    percentage = (
        (
            new_price_number
            - old_price_number
        )
        / old_price_number
    ) * 100

    return round(
        percentage,
        2,
    )


def calculate_supplier_delay_confidence(
    delay_days: int,
) -> tuple[float, str]:
    confidence = 0.65

    if delay_days >= 10:
        confidence += 0.30
        reason = (
            "The purchase order has exceeded the expected "
            "delivery date by at least 10 days."
        )

    elif delay_days >= 5:
        confidence += 0.23
        reason = (
            "The purchase order has a significant "
            "supplier delay."
        )

    elif delay_days >= 2:
        confidence += 0.15
        reason = (
            "The supplier delay may affect "
            "inventory continuity."
        )

    elif delay_days >= 1:
        confidence += 0.08
        reason = (
            "The purchase order has recently passed "
            "its expected delivery date."
        )

    else:
        confidence = 0.40
        reason = (
            "No confirmed positive supplier delay "
            "was detected."
        )

    return (
        round(
            clamp(
                confidence,
                0.40,
                0.99,
            ),
            2,
        ),
        (
            f"{reason} The measured delay is "
            f"{delay_days} day(s)."
        ),
    )


def calculate_price_anomaly_confidence(
    increase_percentage: float,
) -> tuple[float, str]:
    confidence = 0.60

    if increase_percentage >= 200:
        confidence += 0.38
        reason = (
            "The price increase exceeded 200%."
        )

    elif increase_percentage >= 100:
        confidence += 0.34
        reason = (
            "The price is at least double "
            "the previous value."
        )

    elif increase_percentage >= 50:
        confidence += 0.28
        reason = (
            "The price increase exceeded the "
            "critical 50% threshold."
        )

    elif increase_percentage >= 25:
        confidence += 0.18
        reason = (
            "The price increase exceeded the "
            "warning threshold."
        )

    elif increase_percentage > 0:
        confidence += 0.08
        reason = (
            "A positive supplier price increase "
            "was detected."
        )

    else:
        confidence = 0.40
        reason = (
            "No positive price increase was detected."
        )

    return (
        round(
            clamp(
                confidence,
                0.40,
                0.99,
            ),
            2,
        ),
        (
            f"{reason} The measured price increase is "
            f"{increase_percentage:.2f}%."
        ),
    )


def calculate_quality_issue_confidence(
    affected_quantity: int,
    issue: str,
) -> tuple[float, str]:
    confidence = 0.65

    if affected_quantity >= 100:
        confidence += 0.30
        reason = (
            "A very large number of defective "
            "units was reported."
        )

    elif affected_quantity >= 40:
        confidence += 0.25
        reason = (
            "A significant number of defective "
            "units was reported."
        )

    elif affected_quantity >= 10:
        confidence += 0.18
        reason = (
            "The reported defect affects multiple "
            "product units."
        )

    elif affected_quantity > 0:
        confidence += 0.10
        reason = (
            "A limited product quality issue "
            "was reported."
        )

    else:
        confidence = 0.45
        reason = (
            "The affected quantity could not "
            "be confirmed."
        )

    if not is_missing(issue):
        confidence += 0.03

    return (
        round(
            clamp(
                confidence,
                0.40,
                0.99,
            ),
            2,
        ),
        (
            f"{reason} The supplier reported "
            f"{affected_quantity} affected unit(s)."
        ),
    )


def create_manual_review_decision(
    event_type: str,
    purchase_order: str,
    product: str,
    supplier: str,
    reason: str,
) -> dict[str, Any]:
    """
    Eksik veya geçersiz parser alanlarında ortak manual review kararı.
    """

    return {
        "source": "SupplierEmail",
        "event_type": event_type,
        "action": "RequestManualReview",
        "priority": "Medium",
        "confidence": 0.55,
        "confidence_reason": reason,
        "requires_approval": True,
        "reason": reason,
        "summary": reason,
        "why_it_matters": (
            "Incomplete supplier information should not "
            "trigger an automatic ERP update."
        ),
        "action_summary": (
            "Send the supplier email to procurement "
            "for manual verification."
        ),
        "expected_outcome": (
            "The procurement team will verify the missing "
            "information before an ERP action is performed."
        ),
        "purchase_order": purchase_order,
        "product": product,
        "supplier": supplier,
        "entity_type": "PurchaseOrder",
        "entity_id": purchase_order,
        "affected_record": purchase_order,
    }


def make_supplier_email_decision(
    parsed_email: dict[str, Any],
) -> dict[str, Any]:
    event_type = parsed_email.get(
        "event_type",
        "Unknown",
    )

    purchase_order = parsed_email.get(
        "purchase_order",
        NOT_FOUND,
    )

    product = parsed_email.get(
        "product",
        NOT_FOUND,
    )

    supplier = parsed_email.get(
        "supplier",
        NOT_FOUND,
    )

    if event_type == "SupplierDeliveryDelay":
        quantity_raw = parsed_email.get(
            "quantity",
            NOT_FOUND,
        )

        quantity = safe_int(
            quantity_raw,
            default=0,
        )

        old_delivery_date = parsed_email.get(
            "old_delivery_date",
            NOT_FOUND,
        )

        new_delivery_date = parsed_email.get(
            "new_delivery_date",
            NOT_FOUND,
        )

        delay_days = calculate_date_difference(
            old_delivery_date,
            new_delivery_date,
        )

        if delay_days is None:
            decision = create_manual_review_decision(
                event_type=event_type,
                purchase_order=purchase_order,
                product=product,
                supplier=supplier,
                reason=(
                    "A delivery delay email was detected, "
                    "but the delivery dates could not be "
                    "calculated reliably."
                ),
            )

            decision.update(
                {
                    "quantity": quantity,
                    "old_delivery_date": old_delivery_date,
                    "new_delivery_date": new_delivery_date,
                    "delay_days": None,
                }
            )

            return decision

        confidence, confidence_reason = (
            calculate_supplier_delay_confidence(
                delay_days
            )
        )

        if delay_days <= 0:
            action = "NoAction"
            priority = "Low"
            requires_approval = False

        elif delay_days >= 10:
            action = "UpdateDeliveryDateAndMitigateRisk"
            priority = "Critical"
            requires_approval = False

        elif delay_days >= 5:
            action = "UpdateDeliveryDateAndMitigateRisk"
            priority = "High"
            requires_approval = False

        else:
            action = "UpdateDeliveryDateAndMitigateRisk"
            priority = "Medium"
            requires_approval = False

        summary = (
            f"{supplier} postponed the delivery of "
            f"{quantity} unit(s) of {product} by "
            f"{delay_days} day(s)."
        )

        if action == "UpdateDeliveryDateAndMitigateRisk":
            action_summary = (
                f"Calculate the stock exposure for {purchase_order} and "
                "send the delay to human approval. The reviewer may accept "
                "the date, reject the notice, or select an active approved "
                "alternative supplier."
            )

        else:
            action_summary = (
                "No delivery date update was initiated."
            )

        return {
            "source": "SupplierEmail",
            "event_type": event_type,
            "action": action,
            "priority": priority,
            "confidence": confidence,
            "confidence_reason": confidence_reason,
            "requires_approval": requires_approval,
            "reason": summary,
            "summary": summary,
            "why_it_matters": (
                "The supplier delay may interrupt inventory "
                "availability and affect customer demand."
            ),
            "action_summary": action_summary,
            "expected_outcome": (
                "No purchase order is changed before the human decision; "
                "the approved choice is then written to ERP and SQL audit."
            ),
            "purchase_order": purchase_order,
            "product": product,
            "supplier": supplier,
            "quantity": quantity,
            "old_delivery_date": old_delivery_date,
            "new_delivery_date": new_delivery_date,
            "delay_days": delay_days,
            "entity_type": "PurchaseOrder",
            "entity_id": purchase_order,
            "affected_record": purchase_order,
        }

    if event_type == "SupplierPriceIncrease":
        old_price = parsed_email.get(
            "old_price",
            NOT_FOUND,
        )

        new_price = parsed_email.get(
            "new_price",
            NOT_FOUND,
        )

        currency = parsed_email.get(
            "currency",
            NOT_FOUND,
        )

        effective_date = parsed_email.get(
            "effective_date",
            NOT_FOUND,
        )

        increase_percentage = (
            calculate_price_increase_percentage(
                old_price,
                new_price,
            )
        )

        if increase_percentage is None:
            decision = create_manual_review_decision(
                event_type=event_type,
                purchase_order=purchase_order,
                product=product,
                supplier=supplier,
                reason=(
                    "A supplier price increase was detected, "
                    "but the old or new price is missing "
                    "or invalid."
                ),
            )

            decision.update(
                {
                    "old_price": old_price,
                    "new_price": new_price,
                    "currency": currency,
                    "effective_date": effective_date,
                    "increase_percentage": None,
                }
            )

            return decision

        confidence, confidence_reason = (
            calculate_price_anomaly_confidence(
                increase_percentage
            )
        )

        if increase_percentage <= 0:
            action = "NoAction"
            priority = "Low"
            requires_approval = False

        elif increase_percentage >= 50:
            action = "HoldPurchaseOrderAndRequestApproval"
            priority = "Critical"
            requires_approval = True

        elif increase_percentage >= 20:
            action = "RequestManagerApproval"
            priority = "High"
            requires_approval = True

        else:
            action = "ReviewPriceIncrease"
            priority = "Medium"
            requires_approval = True

        summary = (
            f"{supplier} increased the unit price of "
            f"{product} from {old_price} {currency} to "
            f"{new_price} {currency}. The increase is "
            f"{increase_percentage:.2f}%."
        )

        return {
            "source": "SupplierEmail",
            "event_type": event_type,
            "action": action,
            "priority": priority,
            "confidence": confidence,
            "confidence_reason": confidence_reason,
            "requires_approval": requires_approval,
            "reason": summary,
            "summary": summary,
            "why_it_matters": (
                "The new supplier price may increase procurement "
                "costs and reduce the expected purchase margin."
            ),
            "action_summary": (
                f"Send the price change for {purchase_order} "
                f"to the appropriate approval workflow."
            ),
            "expected_outcome": (
                "The price change will be reviewed before "
                "the ERP purchase order is updated."
            ),
            "purchase_order": purchase_order,
            "product": product,
            "supplier": supplier,
            "old_price": old_price,
            "new_price": new_price,
            "currency": currency,
            "effective_date": effective_date,
            "increase_percentage": increase_percentage,
            "entity_type": "PurchaseOrder",
            "entity_id": purchase_order,
            "affected_record": purchase_order,
        }

    if event_type == "SupplierQualityIssue":
        affected_quantity_raw = parsed_email.get(
            "affected_quantity",
            NOT_FOUND,
        )

        affected_quantity = safe_int(
            affected_quantity_raw,
            default=0,
        )

        issue = parsed_email.get(
            "issue",
            NOT_FOUND,
        )

        confidence, confidence_reason = (
            calculate_quality_issue_confidence(
                affected_quantity,
                str(issue),
            )
        )

        if affected_quantity >= 40:
            action = "CreateSupplierQualityClaim"
            priority = "Critical"

        elif affected_quantity >= 10:
            action = "CreateQualityInspection"
            priority = "High"

        elif affected_quantity > 0:
            action = "RecordQualityIssue"
            priority = "Medium"

        else:
            action = "RequestManualReview"
            priority = "Medium"

        summary = (
            f"{supplier} reported a quality issue affecting "
            f"{affected_quantity} unit(s) of {product}. "
            f"Reported issue: {issue}."
        )

        return {
            "source": "SupplierEmail",
            "event_type": event_type,
            "action": action,
            "priority": priority,
            "confidence": confidence,
            "confidence_reason": confidence_reason,
            "requires_approval": True,
            "reason": summary,
            "summary": summary,
            "why_it_matters": (
                "Defective products may create complaints, "
                "returns and supplier performance problems."
            ),
            "action_summary": (
                f"Create the required quality workflow for "
                f"{purchase_order}."
            ),
            "expected_outcome": (
                "The affected products will be reviewed before "
                "they are accepted, stocked or distributed."
            ),
            "purchase_order": purchase_order,
            "product": product,
            "supplier": supplier,
            "affected_quantity": affected_quantity,
            "issue": issue,
            "entity_type": "PurchaseOrder",
            "entity_id": purchase_order,
            "affected_record": purchase_order,
        }

    return {
        "source": "SupplierEmail",
        "event_type": event_type,
        "action": "NoAction",
        "priority": "Low",
        "confidence": 0.40,
        "confidence_reason": (
            "The supplier email does not match "
            "a supported event type."
        ),
        "requires_approval": False,
        "reason": (
            "No supported supplier scenario was detected."
        ),
        "summary": (
            "The supplier email could not be mapped "
            "to a supported ERP action."
        ),
        "why_it_matters": (
            "Unsupported emails should not trigger "
            "automatic ERP actions."
        ),
        "action_summary": (
            "No ERP action was initiated."
        ),
        "expected_outcome": (
            "The email remains available for manual review."
        ),
        "purchase_order": purchase_order,
        "product": product,
        "supplier": supplier,
        "entity_type": "Unknown",
        "entity_id": None,
        "affected_record": purchase_order,
    }


def make_decision(
    case: dict[str, Any],
) -> dict[str, Any]:
    """
    Mail parser çıktısını Decision Engine'e yönlendirir.
    """

    if case.get("event_type"):
        return make_supplier_email_decision(
            case
        )

    return {
        "action": "NoAction",
        "priority": "Low",
        "confidence": 0.40,
        "confidence_reason": (
            "No supported supplier email event "
            "was provided."
        ),
        "requires_approval": False,
        "reason": (
            "The case does not contain a supported event type."
        ),
        "summary": (
            "No actionable supplier email scenario "
            "was detected."
        ),
        "why_it_matters": (
            "Unknown cases should not trigger "
            "automatic ERP actions."
        ),
        "action_summary": (
            "No ERP action was initiated."
        ),
        "expected_outcome": (
            "The case remains available for manual review."
        ),
        "entity_type": "Unknown",
        "entity_id": None,
        "affected_record": "Unknown",
    }


def print_decision_result(
    decision: dict[str, Any],
) -> None:
    print("\n" + "=" * 60)
    print("AI DECISION ENGINE RESULT")
    print("=" * 60)

    print(
        f"Source            : "
        f"{decision.get('source', 'ERP Rule Engine')}"
    )
    print(
        f"Event Type        : "
        f"{decision.get('event_type', NOT_FOUND)}"
    )
    print(
        f"Action            : "
        f"{decision.get('action', 'NoAction')}"
    )
    print(
        f"Priority          : "
        f"{decision.get('priority', 'Low')}"
    )
    print(
        f"Confidence        : "
        f"{decision.get('confidence', 0.0)}"
    )
    print(
        f"Requires Approval : "
        f"{decision.get('requires_approval', False)}"
    )
    print(
        f"Purchase Order    : "
        f"{decision.get('purchase_order', NOT_FOUND)}"
    )
    print(
        f"Product           : "
        f"{decision.get('product', NOT_FOUND)}"
    )
    print(
        f"Supplier          : "
        f"{decision.get('supplier', NOT_FOUND)}"
    )

    print("-" * 60)

    print(
        f"Summary           : "
        f"{decision.get('summary', NOT_FOUND)}"
    )
    print(
        f"Why It Matters    : "
        f"{decision.get('why_it_matters', NOT_FOUND)}"
    )
    print(
        f"Action Summary    : "
        f"{decision.get('action_summary', NOT_FOUND)}"
    )
    print(
        f"Expected Outcome  : "
        f"{decision.get('expected_outcome', NOT_FOUND)}"
    )

    print("=" * 60)
