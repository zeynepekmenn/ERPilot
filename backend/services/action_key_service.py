import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any


def _json_value(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()

    if isinstance(value, Decimal):
        return str(value)

    return value


def build_action_key(
    case: dict[str, Any],
    decision: dict[str, Any],
) -> str:
    """Build a stable key for one business event and its ERP action."""

    payload = {
        "scenario": case.get("rule_type"),
        "action": decision.get("action"),
        "product_id": case.get("product_id"),
        "purchase_order_id": case.get("purchase_order_id"),
        "price_proposal_id": case.get("price_proposal_id"),
        "inbound_event_id": case.get("inbound_event_id"),
        "supplier_message_id": case.get("supplier_message_id"),
        "order_number": case.get("order_number"),
        "recent_sales": case.get("recent_sales"),
        "current_stock": case.get("current_stock"),
        "latest_sales_order_id": case.get("latest_sales_order_id"),
        "source_reference": case.get("source_reference"),
        "expected_delivery_date": case.get(
            "expected_delivery_date"
        ),
        "new_delivery_date": case.get("new_delivery_date"),
        "historical_average": case.get("historical_average"),
        "latest_unit_cost": case.get("latest_unit_cost"),
        "increase_percentage": case.get("increase_percentage"),
    }

    serialized = json.dumps(
        payload,
        default=_json_value,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:24]
    scenario = str(case.get("rule_type") or "Unknown")
    action = str(decision.get("action") or "NoAction")

    return f"{scenario}:{action}:{digest}"
