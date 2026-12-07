from typing import Any


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _make_demand_spike_decision(
    case: dict[str, Any],
) -> dict[str, Any]:
    recent_sales = _safe_int(case.get("recent_sales"))
    current_stock = _safe_int(case.get("current_stock"))
    recommended_quantity = max(recent_sales - current_stock, 1)

    return {
        "source": "ERPRuleEngine",
        "event_type": "UnexpectedDemandSpike",
        "action": "CreateEmergencyPurchaseOrder",
        "priority": "Critical",
        "confidence": 0.95,
        "confidence_reason": (
            "Recent sales exceeded the configured demand threshold "
            "while available inventory is critically low."
        ),
        "requires_approval": True,
        "recommended_quantity": recommended_quantity,
        "shipping_type": "AirCargo",
        "reason": (
            f"{case.get('product_name', 'Product')} sold "
            f"{recent_sales} units in the last "
            f"{case.get('lookback_hours', 48)} hours while "
            f"only {current_stock} units remain in stock."
        ),
        "summary": "A critical demand spike was detected.",
        "why_it_matters": (
            "Current stock may be exhausted before normal "
            "supplier replenishment arrives."
        ),
        "action_summary": (
            "Compare every active approved supplier and ask a human to "
            "select the supplier before placing the urgent order."
        ),
        "expected_outcome": (
            "The selected supplier, quantity, price, and delivery date will "
            "be written to SQL; the supplier email is sent after approval."
        ),
        "entity_type": "Product",
        "entity_id": case.get("product_id"),
        "affected_record": case.get("product_name"),
    }


def _make_supplier_delay_decision(
    case: dict[str, Any],
) -> dict[str, Any]:
    delay_days = _safe_int(case.get("delay_days"))
    order_number = case.get("order_number", "Purchase order")
    product_name = case.get("product_name", "Product")
    supplier_name = case.get("supplier_name", "Supplier")

    if delay_days >= 10:
        action = "MitigateSupplierDelayRisk"
        priority = "Critical"
        confidence = 0.95
        requires_approval = False
        confidence_reason = (
            "The order is at least 10 days late, which creates a "
            "material supply-continuity risk."
        )
        action_summary = (
            "Analyze inventory exposure and ask a human to accept, reject, "
            "or select an active alternative supplier."
        )
    elif delay_days >= 5:
        action = "MitigateSupplierDelayRisk"
        priority = "High"
        confidence = 0.88
        requires_approval = False
        confidence_reason = (
            "The order is at least 5 days late and requires "
            "procurement escalation."
        )
        action_summary = (
            "Analyze inventory exposure and present the supplier options "
            "for an explicit human decision."
        )
    elif delay_days > 0:
        action = "MitigateSupplierDelayRisk"
        priority = "Medium"
        confidence = 0.78
        requires_approval = False
        confidence_reason = (
            "The confirmed delivery date has passed, but the delay "
            "is still below the escalation threshold."
        )
        action_summary = (
            "Analyze the inventory impact and wait for a traceable human "
            "decision before changing the purchase order."
        )
    else:
        action = "NoAction"
        priority = "Low"
        confidence = 0.45
        requires_approval = False
        confidence_reason = (
            "A positive supplier delay could not be confirmed."
        )
        action_summary = "No supplier-delay action was initiated."

    summary = (
        f"{order_number} for {product_name} is "
        f"{max(delay_days, 0)} day(s) overdue."
    )

    return {
        "source": "ERPRuleEngine",
        "event_type": "SupplierDeliveryDelay",
        "action": action,
        "priority": priority,
        "confidence": confidence,
        "confidence_reason": confidence_reason,
        "requires_approval": requires_approval,
        "reason": (
            f"{supplier_name} has not delivered {order_number}; "
            f"the expected delivery date passed "
            f"{max(delay_days, 0)} day(s) ago."
        ),
        "summary": summary,
        "why_it_matters": (
            "A late inbound order may interrupt inventory "
            "availability and customer fulfilment."
        ),
        "action_summary": action_summary,
        "expected_outcome": (
            "The ERP records the approved mitigation choice before any "
            "source-order change is applied."
        ),
        "purchase_order": order_number,
        "product": product_name,
        "supplier": supplier_name,
        "quantity": _safe_int(case.get("quantity")),
        "delay_days": delay_days,
        "entity_type": "PurchaseOrder",
        "entity_id": case.get("purchase_order_id"),
        "affected_record": order_number,
    }


def _make_price_anomaly_decision(
    case: dict[str, Any],
) -> dict[str, Any]:
    increase_percentage = _safe_float(
        case.get("increase_percentage")
    )
    historical_average = _safe_float(
        case.get("historical_average")
    )
    latest_unit_cost = _safe_float(case.get("latest_unit_cost"))
    order_number = case.get("order_number", "Purchase order")
    product_name = case.get("product_name", "Product")
    supplier_name = case.get("supplier_name", "Supplier")

    if increase_percentage >= 100:
        confidence = 0.98
        confidence_reason = (
            "The latest unit cost is at least double the historical "
            "average."
        )
    elif increase_percentage >= 50:
        confidence = 0.92
        confidence_reason = (
            "The latest unit cost exceeded the configured 50% "
            "critical anomaly threshold."
        )
    else:
        confidence = 0.55
        confidence_reason = (
            "The measured price change is below the configured "
            "critical anomaly threshold."
        )

    is_critical = increase_percentage >= 50
    action = (
        "HoldPurchaseOrderAndRequestApproval"
        if is_critical
        else "NoAction"
    )

    return {
        "source": "ERPRuleEngine",
        "event_type": "SupplierPriceIncrease",
        "action": action,
        "priority": "Critical" if is_critical else "Low",
        "confidence": confidence,
        "confidence_reason": confidence_reason,
        "requires_approval": is_critical,
        "reason": (
            f"The latest unit cost for {product_name} on "
            f"{order_number} is {latest_unit_cost:.2f}; this is "
            f"{increase_percentage:.2f}% above the historical "
            f"average of {historical_average:.2f}."
        ),
        "summary": (
            f"A {increase_percentage:.2f}% purchase-price anomaly "
            f"was detected for {product_name}."
        ),
        "why_it_matters": (
            "An unexplained supplier price increase can raise "
            "procurement cost and reduce expected margin."
        ),
        "action_summary": (
            f"Hold {order_number} and send the price change to "
            "the procurement manager for approval."
            if is_critical
            else "No purchase-order hold was initiated."
        ),
        "expected_outcome": (
            "The anomalous price is reviewed before the purchase "
            "order is approved or released."
        ),
        "purchase_order": order_number,
        "product": product_name,
        "supplier": supplier_name,
        "historical_average": historical_average,
        "latest_unit_cost": latest_unit_cost,
        "increase_percentage": increase_percentage,
        "entity_type": "PurchaseOrder",
        "entity_id": case.get("purchase_order_id"),
        "affected_record": order_number,
    }


def make_erp_decision(
    case: dict[str, Any],
) -> dict[str, Any]:
    rule_type = case.get("rule_type")

    if rule_type == "DemandSpike":
        return _make_demand_spike_decision(case)

    if rule_type == "SupplierDelay":
        return _make_supplier_delay_decision(case)

    if rule_type == "PriceAnomaly":
        return _make_price_anomaly_decision(case)

    return {
        "source": "ERPRuleEngine",
        "event_type": rule_type or "Unknown",
        "action": "NoAction",
        "priority": "Low",
        "confidence": 0.40,
        "confidence_reason": (
            "The ERP rule type is not supported by the decision engine."
        ),
        "requires_approval": False,
        "reason": "The ERP rule type is not supported.",
        "summary": "No supported ERP scenario was detected.",
        "why_it_matters": (
            "Unknown rule types should not trigger automatic actions."
        ),
        "action_summary": "No ERP action was initiated.",
        "expected_outcome": (
            "The case remains available for manual review."
        ),
        "entity_type": "Unknown",
        "entity_id": None,
        "affected_record": "Unknown",
    }
