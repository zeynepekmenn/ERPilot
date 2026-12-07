from datetime import UTC, datetime

from backend.services.erp_action_service import execute_erp_action


def execute_tool(
    case: dict,
    decision: dict,
) -> dict:
    started_at = datetime.now(UTC).replace(tzinfo=None)

    action = decision.get("action", "NoAction")
    product_name = case.get(
        "product_name",
        "the product",
    )
    print("\n==============================")
    print("ERP TOOL EXECUTION")
    print("==============================")
    print(f"Product: {product_name}")
    print(f"Rule: {case.get('rule_type', '-')}")
    print(f"Action: {action}")
    print(f"Priority: {decision.get('priority', '-')}")
    print(
        f"Confidence: "
        f"{decision.get('confidence', 0):.2f}"
    )
    print(
        "Requires Approval: "
        f"{decision.get('requires_approval', False)}"
    )
    print(f"Reason: {decision.get('reason')}")
    print("==============================")

    try:
        result = execute_erp_action(case, decision)
        result["tool_name"] = action
        result["started_at"] = started_at
        result["completed_at"] = datetime.now(UTC).replace(tzinfo=None)
        print(result["tool_result"])
        print("==============================")
        return result

    except Exception as exc:  # noqa: BLE001 - ERP tool boundary
        completed_at = datetime.now(UTC).replace(tzinfo=None)
        tool_result = (
            f"ERP action {action} failed: {exc}"
        )
        print(tool_result)
        print("==============================")
        return {
            "tool_name": action,
            "tool_parameters": {
                "purchase_order_id": case.get(
                    "purchase_order_id"
                ),
                "order_number": case.get("order_number"),
                "supplier_id": case.get("supplier_id"),
                "recommended_quantity": decision.get(
                    "recommended_quantity"
                ),
                "delay_days": case.get("delay_days"),
                "new_delivery_date": case.get(
                    "new_delivery_date"
                ),
                "historical_average": case.get(
                    "historical_average"
                ),
                "latest_unit_cost": case.get(
                    "latest_unit_cost"
                ),
                "increase_percentage": case.get(
                    "increase_percentage"
                ),
            },
            "tool_result": tool_result,
            "execution_status": "Failed",
            "started_at": started_at,
            "completed_at": completed_at,
        }
