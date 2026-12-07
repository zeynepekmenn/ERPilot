import json
import hashlib
import math
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database.database import SessionLocal
from backend.models.approval_request import ApprovalRequest
from backend.models.agent_alert import AgentAlert
from backend.models.agent_execution import AgentExecution
from backend.models.decision_log import DecisionLog
from backend.models.erp_action import ERPAction
from backend.models.inventory import Inventory
from backend.models.order_item import OrderItem
from backend.models.outbound_email import OutboundEmail
from backend.models.price_proposal import PriceProposal
from backend.models.product import Product
from backend.models.product_supplier import ProductSupplier
from backend.models.purchase_order import PurchaseOrder
from backend.models.sales_order import SalesOrder
from backend.models.supplier import Supplier
from backend.models.supplier_message import SupplierMessage
from backend.services.action_key_service import build_action_key
from backend.services.audit_service import record_audit_event
from backend.services.data_origin_service import (
    exclude_legacy_demo_sales,
)
from backend.services.outbound_email_service import (
    compose_purchase_order_email,
    send_purchase_order_email,
)

OPEN_PURCHASE_ORDER_STATUSES = (
    "PendingApproval",
    "Approved",
    "Ordered",
    "Shipped",
    "PartiallyDelivered",
    "OnHold",
    "Delayed",
)
MUTABLE_PURCHASE_ORDER_STATUSES = (
    "PendingApproval",
    "Approved",
    "Ordered",
    "Shipped",
    "PartiallyDelivered",
    "OnHold",
    "Delayed",
)
SALES_DEMAND_STATUSES = (
    "Completed",
    "Delivered",
    "Shipped",
)
MONEY_QUANTIZER = Decimal("0.01")


def utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _audit_correlation_id(action_key: str) -> str:
    return hashlib.sha256(action_key.encode("utf-8")).hexdigest()[:32]


def _to_decimal(value: Any, default: Decimal = Decimal(0)) -> Decimal:
    try:
        return Decimal(str(value))
    except (TypeError, ValueError, ArithmeticError):
        return default


def _money(value: Decimal) -> Decimal:
    return value.quantize(MONEY_QUANTIZER, rounding=ROUND_HALF_UP)


def _parse_datetime(value: Any) -> datetime | None:
    if value is None or value == "":
        return None

    if isinstance(value, datetime):
        return value.replace(tzinfo=None)

    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())

    text = str(value).strip()

    if not text:
        return None

    normalized = text.replace("Z", "+00:00")

    try:
        parsed = datetime.fromisoformat(normalized)
        return parsed.replace(tzinfo=None)
    except ValueError:
        pass

    for date_format in (
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%B %d, %Y",
        "%b %d, %Y",
    ):
        try:
            return datetime.strptime(  # noqa: DTZ007
                text,
                date_format,
            )
        except ValueError:
            continue

    return None


def _load_replay(
    action: ERPAction,
) -> dict[str, Any]:
    try:
        result = json.loads(action.result_json)
    except json.JSONDecodeError:
        result = {
            "execution_status": action.status,
            "tool_result": (
                "The ERP action already exists, but its stored "
                "result could not be decoded."
            ),
            "tool_parameters": {},
        }

    result["idempotent_replay"] = True
    result["erp_action_id"] = action.action_id
    return result


def _find_existing_action(
    db: Session,
    action_key: str,
) -> ERPAction | None:
    return (
        db.query(ERPAction)
        .filter(ERPAction.action_key == action_key)
        .first()
    )


def _store_action(
    db: Session,
    *,
    action_key: str,
    case: dict[str, Any],
    decision: dict[str, Any],
    result: dict[str, Any],
) -> ERPAction:
    action = ERPAction(
        action_key=action_key,
        scenario_name=str(case.get("rule_type") or "Unknown"),
        action_name=str(decision.get("action") or "NoAction"),
        entity_type=str(
            decision.get("entity_type")
            or (
                "PurchaseOrder"
                if case.get("purchase_order_id")
                else "Product"
            )
        ),
        entity_id=str(
            case.get("purchase_order_id")
            or case.get("product_id")
            or ""
        )
        or None,
        source_reference=str(
            case.get("order_number")
            or case.get("product_name")
            or ""
        )
        or None,
        status=str(result.get("execution_status") or "Completed"),
        result_json=json.dumps(
            result,
            ensure_ascii=False,
            default=str,
            sort_keys=True,
        ),
        completed_at=utc_now(),
    )
    db.add(action)
    db.flush()
    result["erp_action_id"] = action.action_id
    action.result_json = json.dumps(
        result,
        ensure_ascii=False,
        default=str,
        sort_keys=True,
    )
    record_audit_event(
        db,
        correlation_id=_audit_correlation_id(action_key),
        event_type="ERPActionRecorded",
        entity_type="ERPAction",
        entity_id=action.action_id,
        operation="INSERT",
        actor="ERPilot",
        source=str(decision.get("source") or "RuleEngine"),
        source_reference=action.source_reference,
        after={
            "action_id": action.action_id,
            "action_key": action.action_key,
            "scenario_name": action.scenario_name,
            "action_name": action.action_name,
            "status": action.status,
        },
        metadata=result,
    )
    return action


def _find_purchase_order(
    db: Session,
    case: dict[str, Any],
) -> PurchaseOrder:
    purchase_order = None
    purchase_order_id = case.get("purchase_order_id")

    if purchase_order_id is not None:
        purchase_order = db.get(PurchaseOrder, int(purchase_order_id))

    if purchase_order is None and case.get("order_number"):
        purchase_order = (
            db.query(PurchaseOrder)
            .filter(
                PurchaseOrder.order_number
                == str(case["order_number"])
            )
            .first()
        )

    if purchase_order is None:
        raise ValueError("Purchase order could not be found.")

    if purchase_order.status not in MUTABLE_PURCHASE_ORDER_STATUSES:
        raise ValueError(
            f"Purchase order {purchase_order.order_number} has "
            f"non-actionable status {purchase_order.status}."
        )

    return purchase_order


def _latest_supplier_cost(
    db: Session,
    *,
    product_id: int,
    supplier_id: int,
) -> Decimal | None:
    latest_cost = (
        db.query(PurchaseOrder.unit_cost)
        .filter(
            PurchaseOrder.product_id == product_id,
            PurchaseOrder.supplier_id == supplier_id,
        )
        .order_by(
            PurchaseOrder.order_date.desc(),
            PurchaseOrder.purchase_order_id.desc(),
        )
        .limit(1)
        .scalar()
    )

    if latest_cost is None:
        return None

    return _to_decimal(latest_cost)


def _supplier_offer_rows(
    db: Session,
    *,
    product_id: int,
    excluded_supplier_id: int | None = None,
) -> list[dict[str, Any]]:
    rows = (
        db.query(ProductSupplier, Supplier)
        .join(
            Supplier,
            Supplier.supplier_id == ProductSupplier.supplier_id,
        )
        .filter(
            ProductSupplier.product_id == product_id,
            ProductSupplier.is_approved == 1,
            Supplier.is_active == 1,
        )
        .all()
    )

    offers: list[dict[str, Any]] = []

    for offer, supplier in rows:
        if (
            excluded_supplier_id is not None
            and supplier.supplier_id == excluded_supplier_id
        ):
            continue

        lead_time_days = (
            offer.lead_time_days
            if offer.lead_time_days is not None
            else supplier.lead_time_days
        )
        offers.append(
            {
                "supplier_id": supplier.supplier_id,
                "supplier_name": supplier.supplier_name,
                "supplier_email": supplier.email,
                "base_unit_cost": _to_decimal(offer.unit_cost),
                "lead_time_days": max(int(lead_time_days), 0),
                "minimum_order_quantity": max(
                    int(offer.minimum_order_quantity),
                    1,
                ),
                "is_preferred": bool(offer.is_preferred),
            }
        )

    offers.sort(
        key=lambda item: (
            not item["is_preferred"],
            item["lead_time_days"],
            item["base_unit_cost"],
            item["supplier_id"],
        )
    )
    return offers


def _supplier_delay_offer_payloads(
    db: Session,
    *,
    product: Product,
    source_order: PurchaseOrder,
    risk: dict[str, Any],
) -> list[dict[str, Any]]:
    """Return every active, approved alternative that carries the product."""

    offers = _supplier_offer_rows(
        db,
        product_id=product.product_id,
        excluded_supplier_id=source_order.supplier_id,
    )
    days_until_stockout = risk.get("days_until_stockout")
    payloads: list[dict[str, Any]] = []
    for offer in offers:
        quantity = max(
            int(source_order.quantity),
            int(offer["minimum_order_quantity"]),
            1,
        )
        unit_cost = _money(_to_decimal(offer["base_unit_cost"]))
        total_amount = _money(unit_cost * Decimal(quantity))
        can_arrive = (
            days_until_stockout is None
            or int(offer["lead_time_days"])
            <= max(math.floor(float(days_until_stockout)), 0)
        )
        payloads.append(
            {
                "supplier_id": int(offer["supplier_id"]),
                "supplier_name": str(offer["supplier_name"]),
                "unit_cost": float(unit_cost),
                "quantity": quantity,
                "total_amount": float(total_amount),
                "lead_time_days": int(offer["lead_time_days"]),
                "minimum_order_quantity": int(
                    offer["minimum_order_quantity"]
                ),
                "is_preferred": bool(offer["is_preferred"]),
                "can_arrive_before_stockout": can_arrive,
                "expected_delivery_date": (
                    utc_now()
                    + timedelta(days=int(offer["lead_time_days"]))
                ).isoformat(),
            }
        )

    payloads.sort(
        key=lambda item: (
            not item["can_arrive_before_stockout"],
            item["lead_time_days"],
            item["total_amount"],
            item["supplier_id"],
        )
    )
    for index, payload in enumerate(payloads):
        payload["recommended"] = index == 0
    return payloads


def _demand_spike_offer_payloads(
    db: Session,
    *,
    product: Product,
    recommended_quantity: int,
) -> list[dict[str, Any]]:
    """Build comparable active supplier options for human DS approval."""

    offers = _supplier_offer_rows(
        db,
        product_id=product.product_id,
    )
    payloads: list[dict[str, Any]] = []
    observed_at = utc_now()
    for offer in offers:
        quantity = max(
            int(recommended_quantity),
            int(offer["minimum_order_quantity"]),
            1,
        )
        unit_cost = _emergency_unit_cost(offer["base_unit_cost"])
        total_amount = _money(unit_cost * Decimal(quantity))
        payloads.append(
            {
                "supplier_id": int(offer["supplier_id"]),
                "supplier_name": str(offer["supplier_name"]),
                "unit_cost": float(unit_cost),
                "quantity": quantity,
                "total_amount": float(total_amount),
                "lead_time_days": int(offer["lead_time_days"]),
                "minimum_order_quantity": int(
                    offer["minimum_order_quantity"]
                ),
                "is_preferred": bool(offer["is_preferred"]),
                "expected_delivery_date": (
                    observed_at
                    + timedelta(days=int(offer["lead_time_days"]))
                ).isoformat(),
            }
        )

    # Replenishment speed is the primary Demand Spike recommendation signal.
    payloads.sort(
        key=lambda item: (
            item["lead_time_days"],
            item["total_amount"],
            not item["is_preferred"],
            item["supplier_id"],
        )
    )
    for index, payload in enumerate(payloads):
        payload["recommended"] = index == 0

    return payloads


def _demand_spike_ai_insight(
    supplier_options: list[dict[str, Any]],
) -> str | None:
    if not supplier_options:
        return None

    recommended = supplier_options[0]
    if len(supplier_options) == 1:
        return (
            f"{recommended['supplier_name']}, aktif ve onaylı tek seçenek; "
            f"tahmini teslim süresi {recommended['lead_time_days']} gün. "
            "Nihai onay yine sana ait."
        )

    next_fastest = supplier_options[1]
    advantage = max(
        int(next_fastest["lead_time_days"])
        - int(recommended["lead_time_days"]),
        0,
    )
    comparison = (
        f"en yakın alternatife göre {advantage} gün daha erken"
        if advantage
        else "aynı hızdaki seçenekler içinde daha düşük toplam maliyetle"
    )
    return (
        f"{recommended['supplier_name']}, {recommended['lead_time_days']} "
        f"günlük teslim süresiyle kritik stok riskini {comparison} azaltıyor. "
        "AI bu seçeneği öneriyor; maliyet ve teslim süresini karşılaştırarak "
        "nihai tedarikçiyi sen seçebilirsin."
    )


def demand_spike_supplier_selection(
    db: Session,
    purchase_order: PurchaseOrder,
) -> dict[str, Any]:
    """Return a fresh UI selection model, including legacy pending drafts."""

    product = db.get(Product, purchase_order.product_id)
    if product is None or not product.is_active:
        return {
            "supplier_options": [],
            "recommended_supplier_id": None,
            "ai_insight": None,
        }
    options = _demand_spike_offer_payloads(
        db,
        product=product,
        recommended_quantity=int(purchase_order.quantity),
    )
    return {
        "supplier_options": options,
        "recommended_supplier_id": (
            int(options[0]["supplier_id"]) if options else None
        ),
        "ai_insight": _demand_spike_ai_insight(options),
    }


def _default_product_offer(
    db: Session,
    product: Product,
) -> dict[str, Any] | None:
    supplier = db.get(Supplier, product.supplier_id)

    if supplier is None or not supplier.is_active:
        return None

    latest_cost = _latest_supplier_cost(
        db,
        product_id=product.product_id,
        supplier_id=supplier.supplier_id,
    )
    base_unit_cost = latest_cost or _to_decimal(product.unit_price)

    return {
        "supplier_id": supplier.supplier_id,
        "supplier_name": supplier.supplier_name,
        "base_unit_cost": base_unit_cost,
        "lead_time_days": max(int(supplier.lead_time_days), 0),
        "minimum_order_quantity": 1,
        "is_preferred": True,
    }


def _select_offer(
    db: Session,
    *,
    product: Product,
    excluded_supplier_id: int | None = None,
    maximum_lead_time_days: int | None = None,
    allow_default_supplier: bool,
) -> dict[str, Any] | None:
    offers = _supplier_offer_rows(
        db,
        product_id=product.product_id,
        excluded_supplier_id=excluded_supplier_id,
    )

    if (
        not offers
        and allow_default_supplier
        and product.supplier_id != excluded_supplier_id
    ):
        default_offer = _default_product_offer(db, product)
        if default_offer is not None:
            offers.append(default_offer)

    if maximum_lead_time_days is not None:
        offers = [
            offer
            for offer in offers
            if offer["lead_time_days"] <= maximum_lead_time_days
        ]

    return offers[0] if offers else None


def _emergency_unit_cost(base_unit_cost: Decimal) -> Decimal:
    premium_rate = (
        _to_decimal(settings.emergency_cost_premium_percent)
        / Decimal(100)
    )
    return _money(base_unit_cost * (Decimal(1) + premium_rate))


def _new_order_number(prefix: str) -> str:
    return (
        f"PO-{utc_now().year}-AI-{prefix.upper()}-"
        f"{uuid4().hex[:8].upper()}"
    )


def _ensure_approval_request(
    db: Session,
    *,
    request_key: str,
    scenario_name: str,
    action_name: str,
    entity_type: str,
    entity_id: int | str,
    source_reference: str | None,
    amount: Decimal | None,
    reason: str,
) -> ApprovalRequest:
    request = (
        db.query(ApprovalRequest)
        .filter(ApprovalRequest.request_key == request_key)
        .first()
    )
    if request is not None:
        return request
    request = ApprovalRequest(
        request_key=request_key[:220],
        scenario_name=scenario_name,
        action_name=action_name,
        entity_type=entity_type,
        entity_id=str(entity_id),
        source_reference=source_reference,
        amount=amount,
        currency="TRY",
        status="Pending",
        reason=reason,
        requested_by="ERPilot",
    )
    db.add(request)
    db.flush()
    record_audit_event(
        db,
        correlation_id=_audit_correlation_id(request_key),
        event_type="ApprovalRequestCreated",
        entity_type="ApprovalRequest",
        entity_id=request.approval_request_id,
        operation="INSERT",
        actor="ERPilot",
        source="RuleEngine",
        source_reference=source_reference,
        after={
            "approval_request_id": request.approval_request_id,
            "request_key": request.request_key,
            "scenario_name": request.scenario_name,
            "action_name": request.action_name,
            "entity_type": request.entity_type,
            "entity_id": request.entity_id,
            "amount": request.amount,
            "currency": request.currency,
            "status": request.status,
        },
    )
    return request


def _create_purchase_order(
    db: Session,
    *,
    product: Product,
    offer: dict[str, Any],
    quantity: int,
    scenario: str,
    source_reference: str,
    action_key: str,
) -> tuple[PurchaseOrder, bool]:
    final_quantity = max(
        int(quantity),
        int(offer["minimum_order_quantity"]),
        1,
    )
    unit_cost = _emergency_unit_cost(offer["base_unit_cost"])
    total_amount = _money(unit_cost * Decimal(final_quantity))
    requires_approval = (
        scenario == "DemandSpike"
        or total_amount > _to_decimal(settings.autonomous_po_limit)
    )
    status = "PendingApproval" if requires_approval else "Ordered"
    prefix = "DS" if scenario == "DemandSpike" else "SD"
    purchase_order = PurchaseOrder(
        order_number=_new_order_number(prefix),
        product_id=product.product_id,
        supplier_id=int(offer["supplier_id"]),
        quantity=final_quantity,
        unit_cost=unit_cost,
        total_amount=total_amount,
        status=status,
        order_date=utc_now(),
        expected_delivery_date=(
            utc_now()
            + timedelta(days=int(offer["lead_time_days"]))
        ),
        created_by=(
            f"ERPilot:{scenario}:{source_reference}"
        )[:50],
    )
    db.add(purchase_order)
    db.flush()
    record_audit_event(
        db,
        correlation_id=_audit_correlation_id(action_key),
        event_type="AutonomousPurchaseOrderCreated",
        entity_type="PurchaseOrder",
        entity_id=purchase_order.purchase_order_id,
        operation="INSERT",
        actor="ERPilot",
        source="RuleEngine",
        source_reference=source_reference,
        after=_purchase_order_result(purchase_order),
        metadata={
            "scenario": scenario,
            "action_key": action_key,
            "supplier_name": offer["supplier_name"],
        },
    )
    if requires_approval:
        _ensure_approval_request(
            db,
            request_key=f"{action_key}:PO",
            scenario_name=scenario,
            action_name="ApprovePurchaseOrder",
            entity_type="PurchaseOrder",
            entity_id=purchase_order.purchase_order_id,
            source_reference=purchase_order.order_number,
            amount=total_amount,
            reason=(
                "Active approved suppliers were compared for the critical "
                "stock requirement. Human supplier selection and approval "
                "are required before ordering."
                if scenario == "DemandSpike"
                else (
                    "The automatically generated purchase order exceeds "
                    "the configured autonomous financial limit."
                )
            ),
        )
    return purchase_order, requires_approval


def _find_open_agent_order(
    db: Session,
    *,
    product_id: int,
    created_by_prefix: str,
) -> PurchaseOrder | None:
    return (
        db.query(PurchaseOrder)
        .filter(
            PurchaseOrder.product_id == product_id,
            PurchaseOrder.status.in_(OPEN_PURCHASE_ORDER_STATUSES),
            PurchaseOrder.created_by.like(
                f"{created_by_prefix[:45]}%"
            ),
        )
        .order_by(PurchaseOrder.purchase_order_id.desc())
        .first()
    )


def _inventory_snapshot(
    db: Session,
    product_id: int,
) -> tuple[int, int, int]:
    rows = (
        db.query(
            Inventory.quantity_on_hand,
            Inventory.reserved_quantity,
        )
        .filter(Inventory.product_id == product_id)
        .all()
    )
    on_hand = sum(int(row.quantity_on_hand or 0) for row in rows)
    reserved = sum(int(row.reserved_quantity or 0) for row in rows)
    available = sum(
        max(
            int(row.quantity_on_hand or 0)
            - int(row.reserved_quantity or 0),
            0,
        )
        for row in rows
    )
    return on_hand, reserved, available


def _average_daily_demand(
    db: Session,
    product_id: int,
) -> tuple[float, int]:
    lookback_days = max(
        int(settings.demand_forecast_lookback_days),
        1,
    )
    since = utc_now() - timedelta(days=lookback_days)
    quantity_query = (
        db.query(func.coalesce(func.sum(OrderItem.quantity), 0))
        .join(
            SalesOrder,
            SalesOrder.sales_order_id == OrderItem.sales_order_id,
        )
        .filter(
            OrderItem.product_id == product_id,
            SalesOrder.order_date >= since,
            SalesOrder.status.in_(SALES_DEMAND_STATUSES),
        )
    )
    quantity = exclude_legacy_demo_sales(quantity_query).scalar()
    total_quantity = int(quantity or 0)
    return total_quantity / lookback_days, total_quantity


def _risk_snapshot(
    db: Session,
    *,
    product_id: int,
    horizon_date: datetime,
) -> dict[str, Any]:
    now = utc_now()
    on_hand, reserved, available = _inventory_snapshot(
        db,
        product_id,
    )
    average_daily_demand, lookback_quantity = _average_daily_demand(
        db,
        product_id,
    )
    seconds_to_horizon = max(
        (horizon_date - now).total_seconds(),
        0,
    )
    horizon_days = max(
        math.ceil(seconds_to_horizon / 86_400),
        1,
    )
    projected_demand = math.ceil(
        average_daily_demand * horizon_days
    )
    shortage_quantity = max(projected_demand - available, 0)

    if average_daily_demand > 0:
        days_until_stockout = available / average_daily_demand
        stockout_date = now + timedelta(days=days_until_stockout)
    else:
        days_until_stockout = None
        stockout_date = None

    return {
        "on_hand_quantity": on_hand,
        "reserved_quantity": reserved,
        "available_quantity": available,
        "lookback_sales_quantity": lookback_quantity,
        "average_daily_demand": round(average_daily_demand, 4),
        "forecast_horizon_days": horizon_days,
        "forecast_horizon_date": horizon_date.isoformat(),
        "projected_demand": projected_demand,
        "shortage_quantity": shortage_quantity,
        "days_until_stockout": (
            round(days_until_stockout, 2)
            if days_until_stockout is not None
            else None
        ),
        "stockout_date": (
            stockout_date.isoformat()
            if stockout_date is not None
            else None
        ),
    }


def _purchase_order_result(
    purchase_order: PurchaseOrder,
) -> dict[str, Any]:
    return {
        "purchase_order_id": purchase_order.purchase_order_id,
        "order_number": purchase_order.order_number,
        "supplier_id": purchase_order.supplier_id,
        "quantity": purchase_order.quantity,
        "unit_cost": float(purchase_order.unit_cost),
        "total_amount": float(purchase_order.total_amount),
        "status": purchase_order.status,
        "expected_delivery_date": (
            purchase_order.expected_delivery_date.isoformat()
            if purchase_order.expected_delivery_date
            else None
        ),
    }


def _send_and_record_purchase_order_email(
    db: Session,
    *,
    purchase_order: PurchaseOrder,
    product: Product,
    supplier: Supplier,
    action_key: str,
    actor: str,
    source: str,
) -> dict[str, Any]:
    """Create/update the SQL outbox and attempt one supplier PO email."""

    outbox = (
        db.query(OutboundEmail)
        .filter(
            OutboundEmail.related_entity_type == "PurchaseOrder",
            OutboundEmail.related_entity_id
            == purchase_order.purchase_order_id,
        )
        .order_by(OutboundEmail.outbound_email_id.desc())
        .first()
    )
    if outbox is None:
        email_message = compose_purchase_order_email(
            recipient=supplier.email,
            supplier_name=supplier.supplier_name,
            order_number=purchase_order.order_number,
            product_name=product.product_name,
            quantity=purchase_order.quantity,
            unit_cost=purchase_order.unit_cost,
            total_amount=purchase_order.total_amount,
            expected_delivery_date=(
                purchase_order.expected_delivery_date.date().isoformat()
                if purchase_order.expected_delivery_date
                else "Belirlenmedi"
            ),
        )
        outbox = OutboundEmail(
            related_entity_type="PurchaseOrder",
            related_entity_id=purchase_order.purchase_order_id,
            source_reference=purchase_order.order_number,
            recipient_email=supplier.email,
            subject=str(email_message["Subject"]),
            body_text=email_message.get_content(),
            status="Pending",
            attempt_count=0,
        )
        db.add(outbox)
        db.flush()
        record_audit_event(
            db,
            correlation_id=_audit_correlation_id(action_key),
            event_type="SupplierPurchaseOrderEmailQueued",
            entity_type="OutboundEmail",
            entity_id=outbox.outbound_email_id,
            operation="INSERT",
            actor=actor,
            source=source,
            source_reference=purchase_order.order_number,
            after={
                "outbound_email_id": outbox.outbound_email_id,
                "recipient_email": outbox.recipient_email,
                "status": outbox.status,
                "purchase_order_id": purchase_order.purchase_order_id,
            },
            metadata={"action_key": action_key},
        )
    if outbox.status == "Sent":
        return {
            "status": "Sent",
            "recipient": outbox.recipient_email,
            "outbound_email_id": outbox.outbound_email_id,
            "message": "Satın alma siparişi e-postası daha önce gönderildi.",
            "idempotent_replay": True,
        }

    try:
        email_result = send_purchase_order_email(
            recipient=supplier.email,
            supplier_name=supplier.supplier_name,
            order_number=purchase_order.order_number,
            product_name=product.product_name,
            quantity=purchase_order.quantity,
            unit_cost=purchase_order.unit_cost,
            total_amount=purchase_order.total_amount,
            expected_delivery_date=(
                purchase_order.expected_delivery_date.date().isoformat()
                if purchase_order.expected_delivery_date
                else "Belirlenmedi"
            ),
        )
    except Exception as exc:  # SMTP failure must remain visible in SQL.
        email_result = {
            "status": "Failed",
            "recipient": supplier.email,
            "message": f"Tedarikçi e-postası gönderilemedi: {exc}",
        }
    outbox.attempt_count += 1
    outbox.updated_at = utc_now()
    outbox.status = str(email_result["status"])
    outbox.last_error = (
        None
        if outbox.status == "Sent"
        else str(email_result.get("message") or "E-posta gönderilemedi.")
    )
    outbox.sent_at = utc_now() if outbox.status == "Sent" else None
    email_result["outbound_email_id"] = outbox.outbound_email_id
    record_audit_event(
        db,
        correlation_id=_audit_correlation_id(action_key),
        event_type=(
            "SupplierPurchaseOrderEmailSent"
            if outbox.status == "Sent"
            else "SupplierPurchaseOrderEmailNotSent"
        ),
        entity_type="OutboundEmail",
        entity_id=outbox.outbound_email_id,
        operation="EMAIL",
        actor=actor,
        source=source,
        source_reference=purchase_order.order_number,
        after=email_result,
        metadata={
            "action_key": action_key,
            "attempt_count": outbox.attempt_count,
        },
    )
    return email_result


def _execute_demand_spike(
    db: Session,
    *,
    case: dict[str, Any],
    decision: dict[str, Any],
    action_key: str,
) -> dict[str, Any]:
    product_id = int(case["product_id"])
    product = db.get(Product, product_id)

    if product is None or not product.is_active:
        raise ValueError("Demand Spike product is not active or missing.")

    created_by_prefix = f"ERPilot:DemandSpike:REAL:{product_id}"
    existing_order = _find_open_agent_order(
        db,
        product_id=product_id,
        created_by_prefix=created_by_prefix,
    )

    if existing_order is not None:
        requires_approval = existing_order.status == "PendingApproval"
        existing_email_result: dict[str, Any] = {
            "status": "AwaitingApproval",
            "recipient": None,
            "message": "Finansal onaydan sonra sipariş e-postası gönderilecek.",
        }
        if not requires_approval:
            existing_supplier = db.get(Supplier, existing_order.supplier_id)
            if existing_supplier is None:
                raise ValueError("Existing Demand Spike supplier is missing.")
            existing_email_result = _send_and_record_purchase_order_email(
                db,
                purchase_order=existing_order,
                product=product,
                supplier=existing_supplier,
                action_key=action_key,
                actor="ERPilot",
                source="DemandSpikeRecovery",
            )
        result = {
            "execution_status": (
                "PendingApproval"
                if requires_approval
                else "Completed"
            ),
            "tool_result": (
                f"Existing ERPilot replenishment order "
                f"{existing_order.order_number} was reused; no duplicate "
                "purchase order was created. "
                f"Supplier email: {existing_email_result['status']}."
            ),
            "tool_parameters": {
                "action_key": action_key,
                "reused_purchase_order": True,
                "created_purchase_order": _purchase_order_result(
                    existing_order
                ),
                "requires_approval": requires_approval,
                "supplier_email": existing_email_result,
            },
        }
        _store_action(
            db,
            action_key=action_key,
            case=case,
            decision=decision,
            result=result,
        )
        return result

    recommended_quantity = max(
        int(decision.get("recommended_quantity") or 0),
        1,
    )
    supplier_options = _demand_spike_offer_payloads(
        db,
        product=product,
        recommended_quantity=recommended_quantity,
    )
    if not supplier_options:
        raise ValueError(
            "No active approved supplier is available for the product."
        )

    recommended_option = supplier_options[0]
    current_offers = _supplier_offer_rows(
        db,
        product_id=product.product_id,
    )
    offer = next(
        row
        for row in current_offers
        if int(row["supplier_id"])
        == int(recommended_option["supplier_id"])
    )
    purchase_order, requires_approval = _create_purchase_order(
        db,
        product=product,
        offer=offer,
        quantity=recommended_quantity,
        scenario="DemandSpike",
        source_reference=f"REAL:{product_id}",
        action_key=action_key,
    )
    order_result = _purchase_order_result(purchase_order)
    supplier = db.get(Supplier, int(offer["supplier_id"]))
    supplier_email_result: dict[str, Any] = {
        "status": "AwaitingApproval",
        "recipient": supplier.email if supplier else None,
        "message": (
            "Tedarikçi seçimi ve insan onayından sonra sipariş e-postası "
            "gönderilecek."
        ),
    }
    if not requires_approval:
        if supplier is None:
            raise ValueError("Demand Spike supplier could not be loaded.")
        supplier_email_result = _send_and_record_purchase_order_email(
            db,
            purchase_order=purchase_order,
            product=product,
            supplier=supplier,
            action_key=action_key,
            actor="ERPilot",
            source="DemandSpike",
        )
    execution_status = (
        "PendingApproval" if requires_approval else "Completed"
    )
    result = {
        "execution_status": execution_status,
        "tool_result": (
            f"Emergency purchase order {purchase_order.order_number} "
            f"was created in ERP for {purchase_order.quantity} unit(s) "
            f"of {product.product_name} from {offer['supplier_name']}. "
            f"Status: {purchase_order.status}. "
            f"Supplier email: {supplier_email_result['status']}."
        ),
        "tool_parameters": {
            "action_key": action_key,
            "created_purchase_order": order_result,
            "supplier_name": offer["supplier_name"],
            "supplier_email": supplier_email_result,
            "supplier_options": supplier_options,
            "recommended_supplier_id": int(
                recommended_option["supplier_id"]
            ),
            "ai_insight": _demand_spike_ai_insight(supplier_options),
            "selected_supplier_id": None,
            "shipping_type": decision.get("shipping_type"),
            "requires_approval": requires_approval,
            "autonomous_po_limit": float(
                settings.autonomous_po_limit
            ),
        },
    }
    _store_action(
        db,
        action_key=action_key,
        case=case,
        decision=decision,
        result=result,
    )
    return result


def resolve_demand_spike_approval(
    db: Session,
    *,
    approval_request_id: int,
    choice: str,
    supplier_id: int | None,
    actor: str,
) -> dict[str, Any]:
    """Apply the human DS supplier choice, update SQL, and email once."""

    approval = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.approval_request_id
            == int(approval_request_id)
        )
        .with_for_update()
        .first()
    )
    if approval is None or approval.scenario_name != "DemandSpike":
        raise ValueError("Demand Spike onay talebi bulunamadı.")
    if choice not in {"approve_order", "reject_order"}:
        raise ValueError("Geçersiz Demand Spike kararı.")
    if choice == "approve_order" and supplier_id is None:
        raise ValueError("Siparişi onaylamak için bir tedarikçi seçmelisin.")
    action_key = approval.request_key.removesuffix(":PO")
    action = (
        db.query(ERPAction)
        .filter(ERPAction.action_key == action_key)
        .with_for_update()
        .first()
    )
    if action is None:
        raise ValueError("Onaya bağlı Demand Spike aksiyonu bulunamadı.")
    result = json.loads(action.result_json)
    parameters = result.get("tool_parameters") or {}
    if approval.status != "Pending":
        same_supplier = (
            choice != "approve_order"
            or int(parameters.get("selected_supplier_id") or 0)
            == int(supplier_id or 0)
        )
        if parameters.get("resolved_choice") == choice and same_supplier:
            result["idempotent_replay"] = True
            return result
        raise ValueError("Bu Demand Spike kararı daha önce sonuçlandırıldı.")
    created_order = parameters.get("created_purchase_order") or {}
    purchase_order = db.get(
        PurchaseOrder,
        int(created_order.get("purchase_order_id") or 0),
    )
    if purchase_order is None:
        raise ValueError("Demand Spike satın alma siparişi bulunamadı.")
    product = db.get(Product, purchase_order.product_id)
    if product is None:
        raise ValueError("Sipariş ürün kaydı bulunamadı.")
    if not parameters.get("supplier_options"):
        parameters.update(
            demand_spike_supplier_selection(db, purchase_order)
        )
    parameters["resolved_choice"] = choice
    parameters["resolved_by"] = actor
    parameters["resolved_at"] = utc_now().isoformat()
    previous_order = _purchase_order_result(purchase_order)
    if choice == "approve_order":
        stored_supplier_ids = {
            int(option["supplier_id"])
            for option in parameters.get("supplier_options") or []
        }
        if int(supplier_id) not in stored_supplier_ids:
            raise ValueError(
                "Seçilen tedarikçi bu Demand Spike onayının seçenekleri "
                "arasında değil."
            )
        active_offers = _supplier_offer_rows(
            db,
            product_id=product.product_id,
        )
        selected_offer = next(
            (
                offer
                for offer in active_offers
                if int(offer["supplier_id"]) == int(supplier_id)
            ),
            None,
        )
        if selected_offer is None:
            raise ValueError(
                "Seçilen tedarikçi artık aktif/onaylı değil veya ürünü "
                "sağlamıyor."
            )
        supplier = db.get(Supplier, int(supplier_id))
        if supplier is None:
            raise ValueError("Seçilen tedarikçi kaydı bulunamadı.")
        final_quantity = max(
            int(purchase_order.quantity),
            int(selected_offer["minimum_order_quantity"]),
            1,
        )
        unit_cost = _emergency_unit_cost(
            selected_offer["base_unit_cost"]
        )
        purchase_order.supplier_id = int(supplier_id)
        purchase_order.quantity = final_quantity
        purchase_order.unit_cost = unit_cost
        purchase_order.total_amount = _money(
            unit_cost * Decimal(final_quantity)
        )
        purchase_order.expected_delivery_date = (
            utc_now()
            + timedelta(days=int(selected_offer["lead_time_days"]))
        )
        purchase_order.status = "Ordered"
        approval.status = "Approved"
        approval.amount = purchase_order.total_amount
        parameters["selected_supplier_id"] = int(supplier_id)
        parameters["selected_supplier_name"] = supplier.supplier_name
        parameters["supplier_name"] = supplier.supplier_name
        email_result = _send_and_record_purchase_order_email(
            db,
            purchase_order=purchase_order,
            product=product,
            supplier=supplier,
            action_key=action_key,
            actor=actor,
            source="DemandSpikeApproval",
        )
        parameters["supplier_email"] = email_result
        message = (
            f"Demand Spike siparişi {purchase_order.order_number}, "
            f"{supplier.supplier_name} seçilerek onaylandı; "
            f"tedarikçi e-postası {email_result['status']}."
        )
    else:
        purchase_order.status = "Rejected"
        approval.status = "Rejected"
        message = (
            f"Demand Spike siparişi {purchase_order.order_number} reddedildi; "
            "tedarikçi e-postası gönderilmedi."
        )
    approval.resolved_at = utc_now()
    parameters["approval_status"] = approval.status
    parameters["created_purchase_order"] = _purchase_order_result(
        purchase_order
    )
    result["execution_status"] = "Completed"
    result["tool_result"] = message
    action.status = "Completed"
    action.completed_at = utc_now()
    action.result_json = json.dumps(
        result,
        ensure_ascii=False,
        default=str,
        sort_keys=True,
    )
    decision_log, execution, alert = _linked_action_records(
        db,
        action_key=action_key,
        scenario_name="DemandSpike",
    )
    if decision_log is not None:
        decision_log.status = "Completed"
    if execution is not None:
        execution.execution_status = "Completed"
        execution.tool_result = message
        execution.tool_parameters = json.dumps(
            parameters,
            ensure_ascii=False,
            default=str,
        )
        execution.completed_at = utc_now()
    if alert is not None:
        alert.status = "Completed"
        alert.severity = "Info"
        alert.message = message
    record_audit_event(
        db,
        correlation_id=_audit_correlation_id(action_key),
        event_type=(
            "DemandSpikeOrderApproved"
            if choice == "approve_order"
            else "DemandSpikeOrderRejected"
        ),
        entity_type="PurchaseOrder",
        entity_id=purchase_order.purchase_order_id,
        operation="UPDATE",
        actor=actor,
        source="OperationsUI",
        source_reference=purchase_order.order_number,
        before=previous_order,
        after=_purchase_order_result(purchase_order),
        metadata={
            "approval_request_id": approval.approval_request_id,
            "selected_supplier_id": parameters.get(
                "selected_supplier_id"
            ),
        },
    )
    db.commit()
    result["success"] = True
    return result


def _execute_supplier_delay(
    db: Session,
    *,
    case: dict[str, Any],
    decision: dict[str, Any],
    action_key: str,
) -> dict[str, Any]:
    source_order = _find_purchase_order(db, case)
    if source_order.status not in MUTABLE_PURCHASE_ORDER_STATUSES:
        raise ValueError(
            f"{source_order.order_number} siparişi {source_order.status} "
            "durumunda olduğu için gecikme akışına alınamaz."
        )
    product = db.get(Product, source_order.product_id)

    if product is None or not product.is_active:
        raise ValueError("Purchase-order product is missing or inactive.")

    previous_delivery_date = source_order.expected_delivery_date
    previous_status = source_order.status
    supplied_old_date = _parse_datetime(case.get("old_delivery_date"))
    new_delivery_date = _parse_datetime(case.get("new_delivery_date"))
    delivery_date_updated = False

    if case.get("new_delivery_date") and new_delivery_date is None:
        raise ValueError("The confirmed new delivery date is invalid.")

    if new_delivery_date is not None:
        if (
            supplied_old_date is not None
            and previous_delivery_date is not None
            and previous_delivery_date.date()
            not in {
                supplied_old_date.date(),
                new_delivery_date.date(),
            }
        ):
            raise ValueError(
                "The email contains a stale old delivery date; "
                "the ERP purchase order was not changed."
            )

        comparison_date = supplied_old_date or previous_delivery_date
        if (
            comparison_date is not None
            and new_delivery_date <= comparison_date
            and (
                previous_delivery_date is None
                or new_delivery_date.date()
                != previous_delivery_date.date()
            )
        ):
            raise ValueError(
                "The new delivery date does not represent a delay."
            )

    horizon_date = new_delivery_date

    if horizon_date is None or horizon_date <= utc_now():
        horizon_date = utc_now() + timedelta(
            days=max(
                int(settings.fallback_demand_horizon_days),
                1,
            )
        )

    risk = _risk_snapshot(
        db,
        product_id=product.product_id,
        horizon_date=horizon_date,
    )
    shortage_quantity = int(risk["shortage_quantity"])
    sender_verified = bool(case.get("sender_verified", True))
    sender_warning = case.get("sender_verification_warning")
    alternatives = _supplier_delay_offer_payloads(
        db,
        product=product,
        source_order=source_order,
        risk=risk,
    )
    approval_request = _ensure_approval_request(
        db,
        request_key=f"{action_key}:SUPPLIER_DELAY",
        scenario_name="SupplierDelay",
        action_name="ResolveSupplierDelay",
        entity_type="PurchaseOrder",
        entity_id=source_order.purchase_order_id,
        source_reference=source_order.order_number,
        amount=None,
        reason=(
            "Tedarikçi gecikme bildirimi alındı. Bildirimi kabul etme, "
            "reddetme veya aktif/onaylı bir alternatif tedarikçiden yeni "
            "sipariş oluşturma kararı kullanıcı tarafından verilmelidir."
            + (
                " Gönderen adresi PO tedarikçi adresiyle eşleşmedi; bu "
                "uyarı insan karar ekranında ayrıca gösterilir."
                if not sender_verified
                else ""
            )
        ),
    )

    record_audit_event(
        db,
        correlation_id=_audit_correlation_id(action_key),
        event_type="SupplierDelayApprovalRequested",
        entity_type="PurchaseOrder",
        entity_id=source_order.purchase_order_id,
        operation="REVIEW",
        actor="ERPilot",
        source=str(decision.get("source") or "RuleEngine"),
        source_reference=(
            str(case.get("source_reference"))
            if case.get("source_reference")
            else source_order.order_number
        ),
        before={
            "status": previous_status,
            "expected_delivery_date": previous_delivery_date,
        },
        after={
            "status": source_order.status,
            "expected_delivery_date": source_order.expected_delivery_date,
        },
        metadata={
            "action_key": action_key,
            "delivery_date_updated": delivery_date_updated,
            "source_order_unchanged": True,
            "proposed_delivery_date": new_delivery_date,
            "mitigation_status": "AwaitingHumanDecision",
            "shortage_quantity": shortage_quantity,
            "approval_request_id": (
                approval_request.approval_request_id
            ),
            "alternative_supplier_count": len(alternatives),
            "sender_verified": sender_verified,
            "sender_verification_warning": sender_warning,
        },
    )

    date_message = (
        f"{source_order.order_number} için "
        f"{new_delivery_date.date().isoformat()} teslimat tarihli gecikme "
        "bildirimi alındı; mevcut sipariş henüz değiştirilmedi."
        if new_delivery_date
        else (
            f"{source_order.order_number} için gecikme bildirimi alındı; "
            "mevcut sipariş henüz değiştirilmedi."
        )
    )
    risk_message = (
        f" Tahmini stok açığı {shortage_quantity} adet."
        if shortage_quantity > 0
        else " Şu anda teslimat ufkundan önce stok açığı beklenmiyor."
    )
    approval_message = (
        " İnsan onayı zorunludur: gecikmeyi kabul edin, bildirimi reddedin "
        "veya aktif, onaylı ve ürünü sağlayan alternatiflerden birini seçin."
    )

    result = {
        "execution_status": "PendingApproval",
        "tool_result": date_message + risk_message + approval_message,
        "tool_parameters": {
            "action_key": action_key,
            "source_purchase_order_id": (
                source_order.purchase_order_id
            ),
            "source_order_number": source_order.order_number,
            "supplier_message_id": case.get("supplier_message_id"),
            "sender_email": case.get("sender_email"),
            "expected_supplier_email": case.get("expected_supplier_email"),
            "sender_verified": sender_verified,
            "sender_verification_warning": sender_warning,
            "previous_status": previous_status,
            "new_status": previous_status,
            "previous_delivery_date": (
                previous_delivery_date.isoformat()
                if previous_delivery_date
                else None
            ),
            "new_delivery_date": (
                new_delivery_date.isoformat()
                if new_delivery_date
                else None
            ),
            "proposed_delivery_date": (
                new_delivery_date.isoformat()
                if new_delivery_date
                else None
            ),
            "delivery_date_updated": delivery_date_updated,
            "source_order_unchanged": True,
            "inventory_risk": risk,
            "mitigation_status": "AwaitingHumanDecision",
            "approval_request_id": (
                approval_request.approval_request_id
            ),
            "approval_status": approval_request.status,
            "decision_options": [
                {
                    "value": "wait_for_supplier",
                    "label": "Gecikmeyi kabul et",
                },
                {
                    "value": "reject_delay",
                    "label": "Gecikme bildirimini reddet",
                },
                {
                    "value": "order_from_alternative",
                    "label": "Alternatif tedarikçiden yeni sipariş oluştur",
                },
            ],
            "alternative_suppliers": alternatives,
            "recommended_supplier_id": (
                alternatives[0]["supplier_id"]
                if alternatives
                else None
            ),
            "requires_approval": True,
            "critical_alert": shortage_quantity > 0 and not alternatives,
        },
    }
    _store_action(
        db,
        action_key=action_key,
        case=case,
        decision=decision,
        result=result,
    )
    return result


def _linked_action_records(
    db: Session,
    *,
    action_key: str,
    scenario_name: str,
) -> tuple[DecisionLog | None, AgentExecution | None, AgentAlert | None]:
    decision_log = (
        db.query(DecisionLog)
        .filter(
            DecisionLog.scenario_name == scenario_name,
            DecisionLog.reason.contains(f"ActionKey:{action_key}"),
        )
        .order_by(DecisionLog.decision_log_id.desc())
        .first()
    )
    if decision_log is None:
        return None, None, None
    execution = (
        db.query(AgentExecution)
        .filter(
            AgentExecution.decision_log_id
            == decision_log.decision_log_id
        )
        .order_by(AgentExecution.execution_id.desc())
        .first()
    )
    alert = (
        db.query(AgentAlert)
        .filter(
            AgentAlert.execution_id == execution.execution_id
        )
        .first()
        if execution is not None
        else None
    )
    return decision_log, execution, alert


def _update_supplier_delay_resolution_records(
    db: Session,
    *,
    action: ERPAction,
    result: dict[str, Any],
    message: str,
    final_status: str,
) -> None:
    action.status = final_status
    action.completed_at = utc_now()
    result["execution_status"] = final_status
    result["tool_result"] = message
    result["erp_action_id"] = action.action_id
    action.result_json = json.dumps(
        result,
        ensure_ascii=False,
        default=str,
        sort_keys=True,
    )
    decision_log, execution, alert = _linked_action_records(
        db,
        action_key=action.action_key,
        scenario_name="SupplierDelay",
    )
    if decision_log is not None:
        decision_log.status = final_status
    if execution is not None:
        execution.execution_status = final_status
        execution.tool_result = message
        execution.tool_parameters = json.dumps(
            result.get("tool_parameters") or {},
            ensure_ascii=False,
            default=str,
        )
        execution.completed_at = utc_now()
    if alert is not None:
        alert.status = final_status
        alert.severity = "Info" if final_status == "Completed" else "Critical"
        alert.message = message


def _update_supplier_message_resolution(
    db: Session,
    *,
    parameters: dict[str, Any],
    status: str,
) -> None:
    supplier_message_id = parameters.get("supplier_message_id")
    if supplier_message_id is None:
        return
    supplier_message = db.get(SupplierMessage, int(supplier_message_id))
    if supplier_message is None:
        return
    supplier_message.processing_status = status[:50]
    supplier_message.processed_at = utc_now()


def _revert_legacy_preapproval_delay(
    source_order: PurchaseOrder,
    parameters: dict[str, Any],
) -> bool:
    """Undo the old v4.4 behavior for an already-pending approval.

    Earlier builds changed the PO before the human decision. New actions set
    ``source_order_unchanged`` explicitly. For a legacy action, only restore
    the stored original values when the current row still matches the values
    that the old action applied; otherwise stop instead of overwriting a newer
    ERP change.
    """

    if "source_order_unchanged" in parameters:
        return False

    expected_status = str(
        parameters.get("new_status") or source_order.status
    )
    expected_delivery_date = _parse_datetime(
        parameters.get("new_delivery_date")
    )
    current_delivery_date = source_order.expected_delivery_date
    delivery_matches = (
        expected_delivery_date is None
        and current_delivery_date is None
    ) or (
        expected_delivery_date is not None
        and current_delivery_date is not None
        and expected_delivery_date.date() == current_delivery_date.date()
    )
    if source_order.status != expected_status or not delivery_matches:
        raise ValueError(
            "Bekleyen onaydan sonra kaynak sipariş ayrıca değiştirilmiş. "
            "Güncel ERP kaydının üzerine yazmamak için reddetme işlemi "
            "durduruldu."
        )

    previous_status = parameters.get("previous_status")
    previous_delivery_date = _parse_datetime(
        parameters.get("previous_delivery_date")
    )
    if previous_status:
        source_order.status = str(previous_status)
    source_order.expected_delivery_date = previous_delivery_date
    parameters["legacy_preapproval_change_reverted"] = True
    return True


def _ensure_source_order_is_current_for_mutation(
    source_order: PurchaseOrder,
    parameters: dict[str, Any],
) -> None:
    """Prevent an approval from overwriting a newer ERP-side PO change."""

    if source_order.status not in MUTABLE_PURCHASE_ORDER_STATUSES:
        raise ValueError(
            f"{source_order.order_number} siparişi bu onay beklerken "
            f"{source_order.status} durumuna geçmiş. İşlem uygulanmadı."
        )

    is_new_flow = parameters.get("source_order_unchanged") is True
    expected_status = str(
        parameters.get(
            "previous_status" if is_new_flow else "new_status"
        )
        or source_order.status
    )
    expected_delivery_date = _parse_datetime(
        parameters.get(
            "previous_delivery_date"
            if is_new_flow
            else "new_delivery_date"
        )
    )
    current_delivery_date = source_order.expected_delivery_date
    delivery_matches = (
        expected_delivery_date is None
        and current_delivery_date is None
    ) or (
        expected_delivery_date is not None
        and current_delivery_date is not None
        and expected_delivery_date.date() == current_delivery_date.date()
    )
    if source_order.status != expected_status or not delivery_matches:
        raise ValueError(
            "Bekleyen onaydan sonra kaynak sipariş değiştirilmiş. Güncel "
            "ERP kaydının üzerine yazmamak için işlem durduruldu."
        )


def resolve_supplier_delay_approval(
    db: Session,
    *,
    approval_request_id: int,
    choice: str,
    supplier_id: int | None,
    actor: str,
) -> dict[str, Any]:
    """Resolve a supplier-delay decision exactly once.

    The verified email only opens a human decision; it does not mutate the
    source PO. Accepting applies the proposed delivery date, rejecting leaves
    the PO untouched, and choosing an alternative creates a replacement PO,
    cancels the source PO, then sends the selected supplier the new PO email.
    """

    approval = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.approval_request_id
            == int(approval_request_id)
        )
        .with_for_update()
        .first()
    )
    if approval is None or approval.scenario_name != "SupplierDelay":
        raise ValueError("Supplier delay onay talebi bulunamadı.")

    action_key = approval.request_key.removesuffix(":SUPPLIER_DELAY")
    action = (
        db.query(ERPAction)
        .filter(ERPAction.action_key == action_key)
        .with_for_update()
        .first()
    )
    if action is None:
        raise ValueError("Onay talebine bağlı ERP aksiyonu bulunamadı.")
    try:
        result = json.loads(action.result_json)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("ERP aksiyon sonucu okunamadı.") from exc
    parameters = result.get("tool_parameters") or {}

    if approval.status != "Pending":
        prior_choice = parameters.get("resolved_choice")
        if prior_choice == choice:
            if (
                choice == "order_from_alternative"
                and supplier_id is not None
                and int(parameters.get("selected_supplier_id") or 0)
                != int(supplier_id)
            ):
                raise ValueError(
                    "Bu karar daha önce farklı bir alternatif tedarikçiyle "
                    "sonuçlandırıldı."
                )
            result["idempotent_replay"] = True
            return result
        raise ValueError("Bu supplier delay kararı daha önce sonuçlandırıldı.")

    if choice not in {
        "wait_for_supplier",
        "reject_delay",
        "order_from_alternative",
    }:
        raise ValueError("Geçersiz supplier delay seçimi.")

    source_order_id = parameters.get("source_purchase_order_id")
    source_order = db.get(PurchaseOrder, int(source_order_id))
    if source_order is None:
        raise ValueError("Kaynak satın alma siparişi bulunamadı.")
    product = db.get(Product, source_order.product_id)
    if product is None or not product.is_active:
        raise ValueError("Sipariş ürünü bulunamadı veya aktif değil.")

    parameters["resolved_choice"] = choice
    parameters["resolved_by"] = actor
    parameters["resolved_at"] = utc_now().isoformat()
    parameters["approval_status"] = "Resolved"
    parameters["mitigation_status"] = {
        "wait_for_supplier": "AcceptedDelay",
        "reject_delay": "RejectedDelay",
        "order_from_alternative": "ReplacementOrderCreated",
    }[choice]
    result["tool_parameters"] = parameters

    if choice == "wait_for_supplier":
        _ensure_source_order_is_current_for_mutation(
            source_order,
            parameters,
        )
        previous_status = source_order.status
        previous_delivery_date = source_order.expected_delivery_date
        proposed_delivery_date = _parse_datetime(
            parameters.get("proposed_delivery_date")
            or parameters.get("new_delivery_date")
        )
        if proposed_delivery_date is not None:
            source_order.expected_delivery_date = proposed_delivery_date
        if source_order.status != "OnHold":
            source_order.status = "Delayed"
        parameters["new_status"] = source_order.status
        parameters["new_delivery_date"] = (
            source_order.expected_delivery_date.isoformat()
            if source_order.expected_delivery_date
            else None
        )
        parameters["delivery_date_updated"] = (
            previous_delivery_date != source_order.expected_delivery_date
        )
        parameters["source_order_unchanged"] = False
        approval.status = "AcceptedDelay"
        approval.resolved_at = utc_now()
        message = (
            f"{source_order.order_number} için gecikme kabul edildi; mevcut "
            "siparişin durumu ve teslimat tarihi güncellendi. Yeni sipariş "
            "oluşturulmadı."
        )
        _update_supplier_delay_resolution_records(
            db,
            action=action,
            result=result,
            message=message,
            final_status="Completed",
        )
        _update_supplier_message_resolution(
            db,
            parameters=parameters,
            status="AcceptedDelay",
        )
        record_audit_event(
            db,
            correlation_id=_audit_correlation_id(action_key),
            event_type="SupplierDelayApplied",
            entity_type="PurchaseOrder",
            entity_id=source_order.purchase_order_id,
            operation="UPDATE",
            actor=actor,
            source="OperationsUI",
            source_reference=source_order.order_number,
            before={
                "status": previous_status,
                "expected_delivery_date": previous_delivery_date,
            },
            after={
                "status": source_order.status,
                "expected_delivery_date": source_order.expected_delivery_date,
            },
            metadata={
                "choice": choice,
                "action_key": action_key,
                "approval_request_id": approval.approval_request_id,
            },
        )
        db.commit()
        result["success"] = True
        return result

    if choice == "reject_delay":
        source_before_rejection = {
            "status": source_order.status,
            "expected_delivery_date": source_order.expected_delivery_date,
        }
        legacy_change_reverted = _revert_legacy_preapproval_delay(
            source_order,
            parameters,
        )
        approval.status = "RejectedDelay"
        approval.resolved_at = utc_now()
        parameters["source_order_final_status"] = source_order.status
        parameters["source_order_unchanged"] = True
        message = (
            f"{source_order.order_number} için tedarikçi gecikme bildirimi "
            "reddedildi. Mevcut sipariş değiştirilmedi ve yeni sipariş "
            "oluşturulmadı."
        )
        _update_supplier_delay_resolution_records(
            db,
            action=action,
            result=result,
            message=message,
            final_status="Completed",
        )
        _update_supplier_message_resolution(
            db,
            parameters=parameters,
            status="RejectedDelay",
        )
        record_audit_event(
            db,
            correlation_id=_audit_correlation_id(action_key),
            event_type="SupplierDelayRejected",
            entity_type="ApprovalRequest",
            entity_id=approval.approval_request_id,
            operation="UPDATE",
            actor=actor,
            source="OperationsUI",
            source_reference=source_order.order_number,
            before={"status": "Pending"},
            after={"status": approval.status},
            metadata={
                "choice": choice,
                "action_key": action_key,
                "source_order_status": source_order.status,
                "source_order_unchanged": True,
                "legacy_preapproval_change_reverted": (
                    legacy_change_reverted
                ),
            },
        )
        if legacy_change_reverted:
            record_audit_event(
                db,
                correlation_id=_audit_correlation_id(action_key),
                event_type="SupplierDelayLegacyChangeReverted",
                entity_type="PurchaseOrder",
                entity_id=source_order.purchase_order_id,
                operation="UPDATE",
                actor=actor,
                source="OperationsUI",
                source_reference=source_order.order_number,
                before=source_before_rejection,
                after={
                    "status": source_order.status,
                    "expected_delivery_date": (
                        source_order.expected_delivery_date
                    ),
                },
                metadata={
                    "action_key": action_key,
                    "approval_request_id": approval.approval_request_id,
                    "reason": "Legacy pre-approval mutation rollback",
                },
            )
        db.commit()
        result["success"] = True
        return result

    if supplier_id is None:
        raise ValueError("Alternatif tedarikçi seçilmelidir.")
    _ensure_source_order_is_current_for_mutation(
        source_order,
        parameters,
    )
    live_offers = _supplier_offer_rows(
        db,
        product_id=product.product_id,
        excluded_supplier_id=source_order.supplier_id,
    )
    selected_offer = next(
        (
            offer
            for offer in live_offers
            if int(offer["supplier_id"]) == int(supplier_id)
        ),
        None,
    )
    if selected_offer is None:
        raise ValueError(
            "Seçilen tedarikçi aktif/onaylı değil veya bu ürünü sağlamıyor."
        )

    quantity = max(
        int(source_order.quantity),
        int(selected_offer["minimum_order_quantity"]),
        1,
    )
    unit_cost = _money(_to_decimal(selected_offer["base_unit_cost"]))
    total_amount = _money(unit_cost * Decimal(quantity))
    replacement_order = PurchaseOrder(
        order_number=_new_order_number("SD"),
        product_id=product.product_id,
        supplier_id=int(selected_offer["supplier_id"]),
        quantity=quantity,
        unit_cost=unit_cost,
        total_amount=total_amount,
        status="Ordered",
        order_date=utc_now(),
        expected_delivery_date=(
            utc_now()
            + timedelta(days=int(selected_offer["lead_time_days"]))
        ),
        created_by=(
            f"ERPilot:SupplierDelay:REAL:{source_order.purchase_order_id}"
        )[:50],
    )
    db.add(replacement_order)
    db.flush()
    previous_source_status = source_order.status
    source_order.status = "Cancelled"
    approval.status = "ApprovedAlternative"
    approval.resolved_at = utc_now()
    replacement_payload = _purchase_order_result(replacement_order)
    parameters["selected_supplier_id"] = int(selected_offer["supplier_id"])
    parameters["selected_supplier_name"] = selected_offer["supplier_name"]
    parameters["replacement_purchase_order"] = replacement_payload
    parameters["source_order_final_status"] = source_order.status
    parameters["source_order_unchanged"] = False

    record_audit_event(
        db,
        correlation_id=_audit_correlation_id(action_key),
        event_type="SupplierDelayReplacementOrderCreated",
        entity_type="PurchaseOrder",
        entity_id=replacement_order.purchase_order_id,
        operation="INSERT",
        actor=actor,
        source="OperationsUI",
        source_reference=source_order.order_number,
        after=replacement_payload,
        metadata={
            "action_key": action_key,
            "source_purchase_order_id": source_order.purchase_order_id,
            "approval_request_id": approval.approval_request_id,
            "supplier_name": selected_offer["supplier_name"],
        },
    )
    record_audit_event(
        db,
        correlation_id=_audit_correlation_id(action_key),
        event_type="SupplierDelaySourceOrderCancelled",
        entity_type="PurchaseOrder",
        entity_id=source_order.purchase_order_id,
        operation="UPDATE",
        actor=actor,
        source="OperationsUI",
        source_reference=source_order.order_number,
        before={"status": previous_source_status},
        after={"status": source_order.status},
        metadata={
            "replacement_purchase_order_id": (
                replacement_order.purchase_order_id
            ),
            "action_key": action_key,
        },
    )
    message = (
        f"{source_order.order_number} iptal edildi. "
        f"{selected_offer['supplier_name']} için "
        f"{replacement_order.order_number} numaralı yeni sipariş canlı SQL'de "
        "Ordered durumunda oluşturuldu. E-posta gönderilmedi."
    )
    _update_supplier_delay_resolution_records(
        db,
        action=action,
        result=result,
        message=message,
        final_status="Completed",
    )
    _update_supplier_message_resolution(
        db,
        parameters=parameters,
        status="ApprovedAlternative",
    )
    db.commit()
    result["success"] = True
    return result


def retry_supplier_delay_email(
    db: Session,
    *,
    approval_request_id: int,
    actor: str,
) -> dict[str, Any]:
    """Retry the SQL-backed supplier PO e-mail without recreating either PO."""

    approval = db.get(ApprovalRequest, int(approval_request_id))
    if approval is None or approval.status != "ApprovedAlternative":
        raise ValueError("Yalnız sonuçlanmış alternatif tedarikçi onayının e-postası tekrar gönderilebilir.")
    action_key = approval.request_key.removesuffix(":SUPPLIER_DELAY")
    action = (
        db.query(ERPAction)
        .filter(ERPAction.action_key == action_key)
        .with_for_update()
        .first()
    )
    if action is None:
        raise ValueError("Onaya bağlı ERP aksiyonu bulunamadı.")
    result = json.loads(action.result_json)
    parameters = result.get("tool_parameters") or {}
    replacement = parameters.get("replacement_purchase_order") or {}
    replacement_id = replacement.get("purchase_order_id")
    supplier_id = parameters.get("selected_supplier_id")
    if not replacement_id or not supplier_id:
        raise ValueError("Yeni sipariş veya alternatif tedarikçi bilgisi bulunamadı.")

    purchase_order = db.get(PurchaseOrder, int(replacement_id))
    supplier = db.get(Supplier, int(supplier_id))
    product = db.get(Product, purchase_order.product_id) if purchase_order else None
    if purchase_order is None or supplier is None or product is None:
        raise ValueError("E-posta için gerekli canlı SQL kayıtları bulunamadı.")

    outbox = (
        db.query(OutboundEmail)
        .filter(
            OutboundEmail.related_entity_type == "PurchaseOrder",
            OutboundEmail.related_entity_id == purchase_order.purchase_order_id,
        )
        .order_by(OutboundEmail.outbound_email_id.desc())
        .first()
    )
    if outbox is None:
        email_message = compose_purchase_order_email(
            recipient=supplier.email,
            supplier_name=supplier.supplier_name,
            order_number=purchase_order.order_number,
            product_name=product.product_name,
            quantity=purchase_order.quantity,
            unit_cost=purchase_order.unit_cost,
            total_amount=purchase_order.total_amount,
            expected_delivery_date=purchase_order.expected_delivery_date.date().isoformat(),
        )
        outbox = OutboundEmail(
            related_entity_type="PurchaseOrder",
            related_entity_id=purchase_order.purchase_order_id,
            source_reference=purchase_order.order_number,
            recipient_email=supplier.email,
            subject=str(email_message["Subject"]),
            body_text=email_message.get_content(),
            status="Pending",
        )
        db.add(outbox)
        db.flush()
    if outbox.status == "Sent":
        return {
            "success": True,
            "idempotent_replay": True,
            "supplier_email": parameters.get("supplier_email"),
        }

    try:
        email_result = send_purchase_order_email(
            recipient=supplier.email,
            supplier_name=supplier.supplier_name,
            order_number=purchase_order.order_number,
            product_name=product.product_name,
            quantity=purchase_order.quantity,
            unit_cost=purchase_order.unit_cost,
            total_amount=purchase_order.total_amount,
            expected_delivery_date=purchase_order.expected_delivery_date.date().isoformat(),
        )
    except Exception as exc:
        email_result = {
            "status": "Failed",
            "recipient": supplier.email,
            "message": f"Tedarikçi e-postası gönderilemedi: {exc}",
        }
    outbox.attempt_count += 1
    outbox.updated_at = utc_now()
    outbox.status = str(email_result["status"])
    outbox.last_error = None if outbox.status == "Sent" else str(email_result.get("message"))
    outbox.sent_at = utc_now() if outbox.status == "Sent" else None
    email_result["outbound_email_id"] = outbox.outbound_email_id
    parameters["supplier_email"] = email_result
    parameters["outbound_email_id"] = outbox.outbound_email_id
    parameters["outbound_email_status"] = outbox.status
    result["tool_parameters"] = parameters
    result["tool_result"] = email_result["message"]
    action.result_json = json.dumps(result, ensure_ascii=False, default=str, sort_keys=True)
    record_audit_event(
        db,
        correlation_id=_audit_correlation_id(action_key),
        event_type=("SupplierPurchaseOrderEmailSent" if outbox.status == "Sent" else "SupplierPurchaseOrderEmailNotSent"),
        entity_type="OutboundEmail",
        entity_id=outbox.outbound_email_id,
        operation="EMAIL_RETRY",
        actor=actor,
        source="OperationsUI",
        source_reference=purchase_order.order_number,
        after=email_result,
        metadata={"action_key": action_key, "attempt_count": outbox.attempt_count},
    )
    db.commit()
    return {"success": outbox.status == "Sent", "supplier_email": email_result}


def _ensure_price_proposal(
    db: Session,
    *,
    purchase_order: PurchaseOrder,
    case: dict[str, Any],
    decision: dict[str, Any],
    action_key: str,
) -> PriceProposal:
    proposal = None
    proposal_id = case.get("price_proposal_id")
    if proposal_id is not None:
        proposal = db.get(PriceProposal, int(proposal_id))
        if (
            proposal is None
            or proposal.purchase_order_id
            != purchase_order.purchase_order_id
        ):
            raise ValueError(
                "The price proposal does not belong to the purchase order."
            )
    if proposal is not None:
        return proposal

    current_unit_cost = _money(_to_decimal(purchase_order.unit_cost))
    proposed_unit_cost = _money(
        _to_decimal(
            case.get("latest_unit_cost"),
            default=current_unit_cost,
        )
    )
    supplied_old_cost = case.get("historical_average")
    if (
        decision.get("source") == "SupplierEmail"
        and supplied_old_cost is not None
        and _money(_to_decimal(supplied_old_cost)) != current_unit_cost
    ):
        raise ValueError(
            "The old price in the supplier email does not match the "
            "stored ERP purchase-order price."
        )
    if proposed_unit_cost <= 0:
        raise ValueError("The proposed supplier price must be positive.")
    increase_percentage = (
        (proposed_unit_cost - current_unit_cost)
        / current_unit_cost
        * Decimal(100)
    ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    proposal = PriceProposal(
        proposal_key=hashlib.sha256(
            action_key.encode("utf-8")
        ).hexdigest(),
        purchase_order_id=purchase_order.purchase_order_id,
        supplier_id=purchase_order.supplier_id,
        old_unit_cost=current_unit_cost,
        proposed_unit_cost=proposed_unit_cost,
        increase_percentage=increase_percentage,
        currency=str(case.get("currency") or "TRY")[:10],
        effective_date=_parse_datetime(case.get("effective_date")),
        source=str(decision.get("source") or "RuleEngine")[:80],
        source_reference=(
            str(case.get("source_reference"))[:200]
            if case.get("source_reference")
            else purchase_order.order_number
        ),
        status="Received",
    )
    db.add(proposal)
    db.flush()
    case["price_proposal_id"] = proposal.price_proposal_id
    record_audit_event(
        db,
        correlation_id=_audit_correlation_id(action_key),
        event_type="SupplierPriceProposalReceived",
        entity_type="PriceProposal",
        entity_id=proposal.price_proposal_id,
        operation="INSERT",
        actor=str(
            case.get("sender_email")
            or decision.get("source")
            or "ERPilot"
        ),
        source=str(decision.get("source") or "RuleEngine"),
        source_reference=proposal.source_reference,
        after={
            "price_proposal_id": proposal.price_proposal_id,
            "purchase_order_id": proposal.purchase_order_id,
            "supplier_id": proposal.supplier_id,
            "old_unit_cost": proposal.old_unit_cost,
            "proposed_unit_cost": proposal.proposed_unit_cost,
            "increase_percentage": proposal.increase_percentage,
            "currency": proposal.currency,
            "status": proposal.status,
        },
    )
    return proposal


def _execute_price_hold(
    db: Session,
    *,
    case: dict[str, Any],
    decision: dict[str, Any],
    action_key: str,
) -> dict[str, Any]:
    purchase_order = _find_purchase_order(db, case)
    proposal = _ensure_price_proposal(
        db,
        purchase_order=purchase_order,
        case=case,
        decision=decision,
        action_key=action_key,
    )
    previous_status = purchase_order.status
    sender_verified = bool(case.get("sender_verified", True))
    purchase_order_held = sender_verified
    if purchase_order_held:
        purchase_order.status = "OnHold"
    proposal_previous_status = proposal.status
    proposal.status = "PendingApproval"
    product = db.get(Product, purchase_order.product_id)
    if product is None or not product.is_active:
        raise ValueError("Price-anomaly product is missing or inactive.")
    approval_request = _ensure_approval_request(
        db,
        request_key=f"{action_key}:PRICE",
        scenario_name="PriceAnomaly",
        action_name="ApproveSupplierPrice",
        entity_type="PriceProposal",
        entity_id=proposal.price_proposal_id,
        source_reference=purchase_order.order_number,
        amount=proposal.proposed_unit_cost,
        reason=str(
            decision.get("reason")
            or "A supplier price anomaly requires approval."
        ),
    )
    record_audit_event(
        db,
        correlation_id=_audit_correlation_id(action_key),
        event_type=(
            "PurchaseOrderHeldForPriceAnomaly"
            if purchase_order_held
            else "PriceAnomalyManualReviewRequested"
        ),
        entity_type="PurchaseOrder",
        entity_id=purchase_order.purchase_order_id,
        operation="UPDATE",
        actor="ERPilot",
        source=str(decision.get("source") or "RuleEngine"),
        source_reference=(
            proposal.source_reference or purchase_order.order_number
        ),
        before={
            "status": previous_status,
            "unit_cost": purchase_order.unit_cost,
        },
        after={
            "status": purchase_order.status,
            "unit_cost": purchase_order.unit_cost,
        },
        metadata={
            "action_key": action_key,
            "price_proposal_id": proposal.price_proposal_id,
            "proposal_previous_status": proposal_previous_status,
            "proposal_status": proposal.status,
            "purchase_order_held": purchase_order_held,
            "approval_request_id": (
                approval_request.approval_request_id
            ),
            "proposed_unit_cost": proposal.proposed_unit_cost,
            "increase_percentage": proposal.increase_percentage,
        },
    )
    record_audit_event(
        db,
        correlation_id=_audit_correlation_id(action_key),
        event_type="PriceProposalSentForApproval",
        entity_type="PriceProposal",
        entity_id=proposal.price_proposal_id,
        operation="UPDATE",
        actor="ERPilot",
        source=str(decision.get("source") or "RuleEngine"),
        source_reference=(
            proposal.source_reference or purchase_order.order_number
        ),
        before={"status": proposal_previous_status},
        after={"status": proposal.status},
        metadata={
            "approval_request_id": (
                approval_request.approval_request_id
            ),
            "action_key": action_key,
        },
    )
    result = {
        "execution_status": "PendingApproval",
        "tool_result": (
            (
                f"Purchase order {purchase_order.order_number} was placed "
                "OnHold in ERP. "
                if purchase_order_held
                else (
                    f"Purchase order {purchase_order.order_number} was not "
                    "changed because the sender requires human verification. "
                )
            )
            + "The proposed price is waiting for an authorized procurement "
            "approval; the tool did not change the stored unit cost."
        ),
        "tool_parameters": {
            "action_key": action_key,
            "purchase_order_id": purchase_order.purchase_order_id,
            "price_proposal_id": proposal.price_proposal_id,
            "approval_request_id": (
                approval_request.approval_request_id
            ),
            "order_number": purchase_order.order_number,
            "previous_status": previous_status,
            "new_status": purchase_order.status,
            "stored_unit_cost": float(proposal.old_unit_cost),
            "historical_average": float(proposal.old_unit_cost),
            "proposed_unit_cost": float(
                proposal.proposed_unit_cost
            ),
            "increase_percentage": float(
                proposal.increase_percentage
            ),
            "unit_cost_changed": False,
            "purchase_order_held": purchase_order_held,
            "requires_approval": True,
            "supplier_message_id": case.get("supplier_message_id"),
            "sender_email": case.get("sender_email"),
            "sender_verified": bool(case.get("sender_verified", True)),
            "sender_verification_warning": case.get(
                "sender_verification_warning"
            ),
            "decision_options": [
                {
                    "value": "accept_price",
                    "label": "Yeni fiyatı kabul et",
                },
                {
                    "value": "reject_price",
                    "label": "Fiyat artışını reddet",
                },
            ],
        },
    }
    _store_action(
        db,
        action_key=action_key,
        case=case,
        decision=decision,
        result=result,
    )
    return result


def _execute_price_review(
    db: Session,
    *,
    case: dict[str, Any],
    decision: dict[str, Any],
    action_key: str,
) -> dict[str, Any]:
    purchase_order = _find_purchase_order(db, case)
    proposal = _ensure_price_proposal(
        db,
        purchase_order=purchase_order,
        case=case,
        decision=decision,
        action_key=action_key,
    )
    previous_status = proposal.status
    proposal.status = "PendingApproval"
    product = db.get(Product, purchase_order.product_id)
    if product is None or not product.is_active:
        raise ValueError("Price-review product is missing or inactive.")
    request = _ensure_approval_request(
        db,
        request_key=f"{action_key}:PRICE",
        scenario_name="PriceAnomaly",
        action_name=str(decision.get("action") or "ReviewPrice"),
        entity_type="PriceProposal",
        entity_id=proposal.price_proposal_id,
        source_reference=purchase_order.order_number,
        amount=proposal.proposed_unit_cost,
        reason=str(decision.get("reason") or "Price review requested."),
    )
    record_audit_event(
        db,
        correlation_id=_audit_correlation_id(action_key),
        event_type="SupplierPriceReviewRequested",
        entity_type="PriceProposal",
        entity_id=proposal.price_proposal_id,
        operation="UPDATE",
        actor="ERPilot",
        source=str(decision.get("source") or "SupplierEmail"),
        source_reference=purchase_order.order_number,
        before={"status": previous_status},
        after={"status": proposal.status},
        metadata={
            "approval_request_id": request.approval_request_id,
            "purchase_order_status": purchase_order.status,
            "purchase_order_held": False,
        },
    )
    result = {
        "execution_status": "PendingApproval",
        "tool_result": (
            f"Supplier price proposal {proposal.price_proposal_id} for "
            f"{purchase_order.order_number} was recorded and sent for "
            "approval. The purchase order price and status were not "
            "changed because the critical hold threshold was not met."
        ),
        "tool_parameters": {
            "action_key": action_key,
            "purchase_order_id": purchase_order.purchase_order_id,
            "price_proposal_id": proposal.price_proposal_id,
            "approval_request_id": request.approval_request_id,
            "stored_unit_cost": float(purchase_order.unit_cost),
            "proposed_unit_cost": float(
                proposal.proposed_unit_cost
            ),
            "increase_percentage": float(
                proposal.increase_percentage
            ),
            "purchase_order_held": False,
            "unit_cost_changed": False,
            "requires_approval": True,
            "supplier_message_id": case.get("supplier_message_id"),
            "sender_email": case.get("sender_email"),
            "sender_verified": bool(case.get("sender_verified", True)),
            "sender_verification_warning": case.get(
                "sender_verification_warning"
            ),
            "decision_options": [
                {"value": "accept_price", "label": "Yeni fiyatı kabul et"},
                {"value": "reject_price", "label": "Fiyat artışını reddet"},
            ],
        },
    }
    _store_action(
        db,
        action_key=action_key,
        case=case,
        decision=decision,
        result=result,
    )
    return result


def _update_price_resolution_records(
    db: Session,
    *,
    action: ERPAction,
    result: dict[str, Any],
    message: str,
) -> None:
    action.status = "Completed"
    action.completed_at = utc_now()
    result["execution_status"] = "Completed"
    result["tool_result"] = message
    result["erp_action_id"] = action.action_id
    action.result_json = json.dumps(
        result,
        ensure_ascii=False,
        default=str,
        sort_keys=True,
    )
    decision_log, execution, alert = _linked_action_records(
        db,
        action_key=action.action_key,
        scenario_name="PriceAnomaly",
    )
    if decision_log is not None:
        decision_log.status = "Completed"
    if execution is not None:
        execution.execution_status = "Completed"
        execution.tool_result = message
        execution.tool_parameters = json.dumps(
            result.get("tool_parameters") or {},
            ensure_ascii=False,
            default=str,
        )
        execution.completed_at = utc_now()
    if alert is not None:
        alert.status = "Completed"
        alert.severity = "Info"
        alert.message = message


def resolve_price_anomaly_approval(
    db: Session,
    *,
    approval_request_id: int,
    choice: str,
    supplier_id: int | None,
    actor: str,
) -> dict[str, Any]:
    """Apply a Price Anomaly decision once and persist every effect in SQL."""

    approval = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.approval_request_id
            == int(approval_request_id)
        )
        .with_for_update()
        .first()
    )
    if approval is None or approval.scenario_name != "PriceAnomaly":
        raise ValueError("Price Anomaly onay talebi bulunamadı.")
    action_key = approval.request_key.removesuffix(":PRICE")
    action = (
        db.query(ERPAction)
        .filter(ERPAction.action_key == action_key)
        .with_for_update()
        .first()
    )
    if action is None:
        raise ValueError("Onay talebine bağlı fiyat aksiyonu bulunamadı.")
    try:
        result = json.loads(action.result_json)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("Fiyat aksiyonu sonucu okunamadı.") from exc
    parameters = result.get("tool_parameters") or {}

    if approval.status != "Pending":
        if parameters.get("resolved_choice") == choice:
            result["idempotent_replay"] = True
            return result
        raise ValueError("Bu Price Anomaly kararı daha önce sonuçlandırıldı.")
    if choice not in {
        "accept_price",
        "reject_price",
    }:
        raise ValueError("Geçersiz Price Anomaly seçimi.")

    proposal = db.get(
        PriceProposal,
        int(parameters.get("price_proposal_id") or approval.entity_id),
    )
    purchase_order = db.get(
        PurchaseOrder,
        int(parameters.get("purchase_order_id") or 0),
    )
    if proposal is None or purchase_order is None:
        raise ValueError("Fiyat önerisi veya satın alma siparişi bulunamadı.")
    product = db.get(Product, purchase_order.product_id)
    if product is None or not product.is_active:
        raise ValueError("Sipariş ürünü bulunamadı veya aktif değil.")

    parameters["resolved_choice"] = choice
    parameters["resolved_by"] = actor
    parameters["resolved_at"] = utc_now().isoformat()
    previous_status = str(parameters.get("previous_status") or "Approved")

    if choice == "accept_price":
        before = {
            "status": purchase_order.status,
            "unit_cost": purchase_order.unit_cost,
            "total_amount": purchase_order.total_amount,
        }
        purchase_order.unit_cost = _money(proposal.proposed_unit_cost)
        purchase_order.total_amount = _money(
            purchase_order.unit_cost * Decimal(purchase_order.quantity)
        )
        purchase_order.status = previous_status
        proposal.status = "AcceptedPrice"
        proposal.resolved_at = utc_now()
        approval.status = "AcceptedPrice"
        approval.resolved_at = utc_now()
        parameters["approved_purchase_order"] = _purchase_order_result(
            purchase_order
        )
        parameters["approval_status"] = approval.status
        message = (
            f"{purchase_order.order_number} için yeni birim fiyat kabul "
            "edildi; birim fiyat ve toplam tutar canlı SQL kaydına işlendi. "
            "Yeni sipariş oluşturulmadı ve e-posta gönderilmedi."
        )
        record_audit_event(
            db,
            correlation_id=_audit_correlation_id(action_key),
            event_type="PriceAnomalyAccepted",
            entity_type="PurchaseOrder",
            entity_id=purchase_order.purchase_order_id,
            operation="UPDATE",
            actor=actor,
            source="OperationsUI",
            source_reference=purchase_order.order_number,
            before=before,
            after={
                "status": purchase_order.status,
                "unit_cost": purchase_order.unit_cost,
                "total_amount": purchase_order.total_amount,
            },
            metadata={
                "approval_request_id": approval.approval_request_id,
                "price_proposal_id": proposal.price_proposal_id,
            },
        )
        _update_price_resolution_records(
            db,
            action=action,
            result=result,
            message=message,
        )
        _update_supplier_message_resolution(
            db,
            parameters=parameters,
            status="AcceptedPrice",
        )
        db.commit()
        result["success"] = True
        return result

    if choice == "reject_price":
        purchase_order.status = previous_status
        proposal.status = "RejectedPrice"
        proposal.resolved_at = utc_now()
        approval.status = "RejectedPrice"
        approval.resolved_at = utc_now()
        parameters["approval_status"] = approval.status
        parameters["source_order_unchanged"] = True
        message = (
            f"{purchase_order.order_number} için fiyat artışı reddedildi; "
            "mevcut fiyat korundu ve yeni sipariş oluşturulmadı."
        )
        record_audit_event(
            db,
            correlation_id=_audit_correlation_id(action_key),
            event_type="PriceAnomalyRejected",
            entity_type="PriceProposal",
            entity_id=proposal.price_proposal_id,
            operation="UPDATE",
            actor=actor,
            source="OperationsUI",
            source_reference=purchase_order.order_number,
            before={"status": "PendingApproval"},
            after={"status": proposal.status},
            metadata={
                "approval_request_id": approval.approval_request_id,
                "purchase_order_status": purchase_order.status,
            },
        )
        _update_price_resolution_records(
            db,
            action=action,
            result=result,
            message=message,
        )
        _update_supplier_message_resolution(
            db,
            parameters=parameters,
            status="RejectedPrice",
        )
        db.commit()
        result["success"] = True
        return result



def _record_non_mutating_action(
    db: Session,
    *,
    case: dict[str, Any],
    decision: dict[str, Any],
    action_key: str,
) -> dict[str, Any]:
    action = str(decision.get("action") or "NoAction")
    requires_approval = bool(decision.get("requires_approval"))
    result = {
        "execution_status": (
            "PendingApproval"
            if requires_approval
            else "Completed"
        ),
        "tool_result": (
            "No ERP mutation was required."
            if action == "NoAction"
            else (
                f"{action} was recorded for an authorized manual "
                "workflow; no automatic financial mutation was made."
            )
        ),
        "tool_parameters": {
            "action_key": action_key,
            "requires_approval": requires_approval,
        },
    }
    _store_action(
        db,
        action_key=action_key,
        case=case,
        decision=decision,
        result=result,
    )
    return result


def execute_erp_action(
    case: dict[str, Any],
    decision: dict[str, Any],
) -> dict[str, Any]:
    """Execute one real, idempotent ERP action in a single transaction."""

    action_key = build_action_key(case, decision)
    action_name = str(decision.get("action") or "NoAction")
    db = SessionLocal()

    try:
        existing_action = _find_existing_action(db, action_key)

        if existing_action is not None:
            return _load_replay(existing_action)

        if action_name in {
            "CreatePurchaseOrder",
            "CreateEmergencyPurchaseOrder",
        }:
            result = _execute_demand_spike(
                db,
                case=case,
                decision=decision,
                action_key=action_key,
            )
        elif action_name in {
            "MitigateSupplierDelayRisk",
            "UpdateDeliveryDateAndMitigateRisk",
        }:
            result = _execute_supplier_delay(
                db,
                case=case,
                decision=decision,
                action_key=action_key,
            )
        elif action_name == "HoldPurchaseOrderAndRequestApproval":
            result = _execute_price_hold(
                db,
                case=case,
                decision=decision,
                action_key=action_key,
            )
        elif action_name in {
            "RequestManagerApproval",
            "ReviewPriceIncrease",
        }:
            result = _execute_price_review(
                db,
                case=case,
                decision=decision,
                action_key=action_key,
            )
        elif action_name in {
            "NoAction",
            "RequestManualReview",
        }:
            result = _record_non_mutating_action(
                db,
                case=case,
                decision=decision,
                action_key=action_key,
            )
        else:
            raise ValueError(
                f"Unsupported ERP action: {action_name}"
            )

        db.commit()
        return result

    except IntegrityError:
        db.rollback()
        existing_action = _find_existing_action(db, action_key)

        if existing_action is not None:
            return _load_replay(existing_action)

        raise

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()
