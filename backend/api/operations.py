import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from backend.config import settings
from backend.database.database import SessionLocal, engine
from backend.models.agent_alert import AgentAlert
from backend.models.agent_execution import AgentExecution
from backend.models.approval_request import ApprovalRequest
from backend.models.audit_event import AuditEvent
from backend.models.decision_log import DecisionLog
from backend.models.erp_action import ERPAction
from backend.models.inventory import Inventory
from backend.models.outbound_email import OutboundEmail
from backend.models.product import Product
from backend.models.purchase_order import PurchaseOrder
from backend.models.rule_run import RuleRun
from backend.models.supplier import Supplier
from backend.models.supplier_message import SupplierMessage
from backend.models.warehouse import Warehouse
from backend.mail_listener.mail_listener import (
    email_listener_is_configured,
    reprocess_supplier_message,
)
from backend.services.data_origin_service import (
    exclude_legacy_demo_purchase_orders,
)
from backend.services.erp_action_service import (
    demand_spike_supplier_selection,
)

router = APIRouter(
    prefix="/operations",
    tags=["Live Operations Console"],
)

SCENARIO_EVENT_TYPES = {
    "SupplierDelay": "SupplierDeliveryDelay",
    "PriceAnomaly": "SupplierPriceIncrease",
    "SupplierQualityIssue": "SupplierQualityIssue",
}


def _decode_json(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    try:
        decoded = json.loads(value)
    except (json.JSONDecodeError, TypeError):
        return {}
    return decoded if isinstance(decoded, dict) else {}


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _mail_summary(message: SupplierMessage) -> str:
    payload = _decode_json(message.parsed_payload_json)
    event_type = str(
        payload.get("event_type") or message.event_type or ""
    )
    order_number = str(
        payload.get("purchase_order")
        or message.purchase_order_number
        or ""
    )

    if event_type == "SupplierDeliveryDelay":
        old_date = payload.get("old_delivery_date")
        new_date = payload.get("new_delivery_date")
        delay_days = payload.get("delay_days")
        parts = [
            f"{order_number} teslimatı" if order_number else "Teslimat",
            (
                f"{old_date} tarihinden {new_date} tarihine ertelendi"
                if old_date and new_date
                else "gecikecek"
            ),
        ]
        if delay_days is not None:
            parts.append(f"({delay_days} gün)")
        return " ".join(parts) + "."

    if event_type == "SupplierPriceIncrease":
        old_price = payload.get("old_price")
        new_price = payload.get("new_price")
        currency = payload.get("currency") or "TRY"
        if old_price is not None and new_price is not None:
            return (
                f"{order_number or 'Sipariş'} için tedarikçi birim fiyatı "
                f"{old_price} {currency} değerinden {new_price} {currency} "
                "değerine çıkarmayı bildirdi."
            )
        return (
            f"{order_number or 'Sipariş'} için tedarikçi fiyat değişikliği "
            "bildirdi."
        )

    if event_type == "SupplierQualityIssue":
        issue = _clean_text(payload.get("issue"))
        quantity = payload.get("affected_quantity")
        detail = issue or "kalite sorunu"
        quantity_text = (
            f", etkilenen miktar {quantity}" if quantity is not None else ""
        )
        return (
            f"{order_number or 'Sipariş'} için {detail} bildirildi"
            f"{quantity_text}."
        )

    body = _clean_text(message.body_text)
    if body:
        return body[:280] + ("…" if len(body) > 280 else "")
    return _clean_text(message.subject) or "E-posta özeti bulunmuyor."


def _price_cause_insight(message: SupplierMessage) -> str | None:
    """Return a short, evidence-aware cause hypothesis for price emails."""
    payload = _decode_json(message.parsed_payload_json)
    event_type = str(payload.get("event_type") or message.event_type or "")
    if event_type != "SupplierPriceIncrease":
        return None

    searchable_text = " ".join(
        (
            _clean_text(message.subject),
            _clean_text(message.body_text),
            _clean_text(payload.get("product")),
        )
    ).casefold()
    explicit_causes = (
        (
            "döviz kuru ve ithal girdi maliyetlerindeki yükseliş",
            ("döviz", "kur art", "kur fark", "ithalat", "ithal girdi"),
        ),
        (
            "hammadde maliyetlerindeki yükseliş",
            ("hammadde", "ham madde", "malzeme maliyet"),
        ),
        (
            "enerji ve üretim maliyetlerindeki yükseliş",
            ("enerji", "elektrik", "doğalgaz", "üretim maliyet"),
        ),
        (
            "lojistik, navlun ve taşıma maliyetlerindeki yükseliş",
            ("lojistik", "navlun", "taşıma", "kargo", "nakliye"),
        ),
        (
            "işçilik maliyetlerindeki yükseliş",
            ("işçilik", "personel maliyet", "ücret art"),
        ),
        (
            "gümrük, vergi veya ithalat maliyetlerindeki değişim",
            ("gümrük", "vergi", "ithalat maliyet"),
        ),
        (
            "bileşen tedarikindeki daralma ve çip maliyetleri",
            ("çip", "chip", "yarı iletken", "bileşen tedarik"),
        ),
    )
    cause = next(
        (
            label
            for label, keywords in explicit_causes
            if any(keyword in searchable_text for keyword in keywords)
        ),
        None,
    )

    product_text = _clean_text(payload.get("product")).casefold()
    if cause is None:
        if any(
            keyword in product_text
            for keyword in (
                "headset",
                "kulaklık",
                "klavye",
                "keyboard",
                "mouse",
                "monitör",
                "monitor",
                "bilgisayar",
                "elektronik",
            )
        ):
            cause = (
                "döviz kuru, ithal elektronik bileşen ve lojistik "
                "maliyetlerindeki baskı"
            )
        else:
            cause = (
                "hammadde, enerji, lojistik veya döviz kuru "
                "maliyetlerindeki yükseliş"
            )

    old_price = payload.get("old_price")
    new_price = payload.get("new_price")
    increase_percentage: float | None = None
    try:
        old_value = float(old_price)
        new_value = float(new_price)
        if old_value > 0:
            increase_percentage = ((new_value - old_value) / old_value) * 100
    except (TypeError, ValueError):
        increase_percentage = None

    first_sentence = (
        "Mail içeriği ve ürün grubu, birim fiyat artışının olası ana "
        f"nedeninin {cause} olduğunu gösteriyor."
    )
    if increase_percentage is None:
        second_sentence = (
            "Kesin neden için tedarikçinin maliyet kırılımı gerekli; bu sonuç "
            "mevcut mail verisine dayalı bir olasılık analizidir."
        )
    elif increase_percentage >= 20:
        second_sentence = (
            f"Yüzde {increase_percentage:.1f} artış, rutin fiyat "
            "güncellemesinden daha güçlü veya birleşik bir maliyet baskısına "
            "işaret ediyor."
        )
    else:
        second_sentence = (
            f"Yüzde {increase_percentage:.1f} artış, dönemsel maliyet ve kur "
            "güncellemesi ihtimalini güçlendiriyor."
        )
    return f"{first_sentence} {second_sentence}"


def _message_payload(message: SupplierMessage) -> dict[str, Any]:
    return {
        "supplier_message_id": message.supplier_message_id,
        "sender_email": message.sender_email,
        "recipient_email": message.recipient_email,
        "subject": message.subject,
        "body_text": message.body_text,
        "summary": _mail_summary(message),
        "price_cause_insight": _price_cause_insight(message),
        "purchase_order_number": message.purchase_order_number,
        "event_type": message.event_type,
        "parser_source": message.parser_source,
        "parsed_payload": _decode_json(message.parsed_payload_json),
        "sender_verified": message.sender_verified,
        "processing_status": message.processing_status,
        "error_message": message.error_message,
        "received_at": message.received_at,
        "processed_at": message.processed_at,
    }


def _purchase_order_payload(
    purchase_order: PurchaseOrder,
    product: Product | None,
    supplier: Supplier | None,
) -> dict[str, Any]:
    return {
        "purchase_order_id": purchase_order.purchase_order_id,
        "order_number": purchase_order.order_number,
        "product_id": purchase_order.product_id,
        "product_name": product.product_name if product else None,
        "supplier_id": purchase_order.supplier_id,
        "supplier_name": supplier.supplier_name if supplier else None,
        "quantity": purchase_order.quantity,
        "unit_cost": float(purchase_order.unit_cost),
        "total_amount": float(purchase_order.total_amount),
        "status": purchase_order.status,
        "order_date": purchase_order.order_date,
        "expected_delivery_date": purchase_order.expected_delivery_date,
        "created_by": purchase_order.created_by,
    }


def _inventory_payload(
    inventory: Inventory,
    product: Product | None,
    warehouse: Warehouse | None,
) -> dict[str, Any]:
    available = (
        inventory.quantity_on_hand - inventory.reserved_quantity
    )
    return {
        "inventory_id": inventory.inventory_id,
        "product_id": inventory.product_id,
        "sku": product.sku if product else None,
        "product_name": (
            product.product_name
            if product
            else f"Ürün #{inventory.product_id}"
        ),
        "warehouse_id": inventory.warehouse_id,
        "warehouse_name": (
            warehouse.warehouse_name
            if warehouse
            else f"Depo #{inventory.warehouse_id}"
        ),
        "warehouse_city": warehouse.city if warehouse else None,
        "warehouse_country": warehouse.country if warehouse else None,
        "quantity_on_hand": inventory.quantity_on_hand,
        "reserved_quantity": inventory.reserved_quantity,
        "available_quantity": available,
        "is_critical": available <= settings.low_stock_threshold,
        "last_updated": inventory.last_updated,
    }


def _order_id_from_parameters(
    parameters: dict[str, Any],
) -> int | None:
    created_order = parameters.get("created_purchase_order") or {}
    mitigation_order = parameters.get("mitigation_purchase_order") or {}
    candidates = (
        parameters.get("source_purchase_order_id"),
        parameters.get("purchase_order_id"),
        created_order.get("purchase_order_id")
        if isinstance(created_order, dict)
        else None,
        mitigation_order.get("purchase_order_id")
        if isinstance(mitigation_order, dict)
        else None,
    )
    for value in candidates:
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return None


def _audit_payload(row: AuditEvent) -> dict[str, Any]:
    return {
        "audit_event_id": row.audit_event_id,
        "event_type": row.event_type,
        "entity_type": row.entity_type,
        "entity_id": row.entity_id,
        "operation": row.operation,
        "actor": row.actor,
        "source": row.source,
        "source_reference": row.source_reference,
        "before": _decode_json(row.before_json),
        "after": _decode_json(row.after_json),
        "metadata": _decode_json(row.metadata_json),
        "created_at": row.created_at,
    }


def _outbound_email_payload(row: OutboundEmail | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "outbound_email_id": row.outbound_email_id,
        "related_entity_type": row.related_entity_type,
        "related_entity_id": row.related_entity_id,
        "source_reference": row.source_reference,
        "recipient_email": row.recipient_email,
        "subject": row.subject,
        "status": row.status,
        "attempt_count": row.attempt_count,
        "last_error": row.last_error,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "sent_at": row.sent_at,
    }


def _supplier_delay_workflow(
    *,
    message: SupplierMessage | None,
    approval: ApprovalRequest | None,
    source_order: dict[str, Any] | None,
    replacement_order: dict[str, Any] | None,
    outbound_email: OutboundEmail | None,
) -> list[dict[str, Any]]:
    del outbound_email  # Supplier Delay akışında e-posta adımı bilinçli olarak yoktur.
    approval_resolved = bool(approval and approval.status != "Pending")
    replacement_created = replacement_order is not None
    return [
        {
            "key": "mail",
            "label": "Gecikme maili",
            "status": (
                "Completed"
                if message
                and message.processing_status
                in {
                    "Processed",
                    "PendingApproval",
                    "AcceptedDelay",
                    "RejectedDelay",
                    "ApprovedAlternative",
                }
                else "Pending"
            ),
            "detail": message.subject if message else "Tedarikçi maili bekleniyor",
        },
        {
            "key": "inventory",
            "label": "SQL stok kontrolü",
            "status": "Completed" if approval else "Pending",
            "detail": "Canlı Inventory ve satış talebi hesaplandı" if approval else "Analiz bekleniyor",
        },
        {
            "key": "approval",
            "label": "İnsan onayı",
            "status": "Completed" if approval_resolved else "PendingApproval",
            "detail": approval.status if approval else "Onay talebi bekleniyor",
        },
        {
            "key": "purchase_order",
            "label": "Sipariş uygulaması",
            "status": "Completed" if approval_resolved else "Pending",
            "detail": (
                f"Yeni PO {replacement_order['order_number']} · Eski PO iptal"
                if replacement_created
                else (
                    "Gecikme kabul edildi · Mevcut PO güncellendi"
                    if approval and approval.status == "AcceptedDelay"
                    else (
                        "Gecikme reddedildi · Mevcut PO değişmedi"
                        if approval and approval.status == "RejectedDelay"
                        else "Mevcut PO değişmedi · İnsan kararı bekleniyor"
                    )
                )
            ),
        },
    ]


def _supplier_message_id(
    audit_rows: list[AuditEvent],
) -> int | None:
    for row in audit_rows:
        match = re.search(
            r"SupplierMessage:(\d+)",
            str(row.source_reference or ""),
            flags=re.IGNORECASE,
        )
        if match:
            return int(match.group(1))
    return None


@router.post("/messages/{supplier_message_id}/reprocess")
def reprocess_message(supplier_message_id: int) -> dict[str, Any]:
    try:
        processed = reprocess_supplier_message(supplier_message_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not processed:
        raise HTTPException(
            status_code=409,
            detail="Mail yeniden işlendi ancak ERP aksiyonu tamamlanamadı.",
        )
    db = SessionLocal()
    try:
        message = db.get(SupplierMessage, supplier_message_id)
        if message is None:
            raise HTTPException(status_code=404, detail="Mail kaydı bulunamadı.")
        return {"success": True, "message": _message_payload(message)}
    finally:
        db.close()


def _fallback_supplier_message(
    messages: list[SupplierMessage],
    *,
    scenario_name: str,
    order_number: str | None,
    created_at: datetime,
) -> SupplierMessage | None:
    if not order_number:
        return None
    expected_event = SCENARIO_EVENT_TYPES.get(scenario_name)
    candidates = [
        message
        for message in messages
        if message.purchase_order_number == order_number
        and (
            expected_event is None
            or message.event_type == expected_event
        )
        and abs((created_at - message.received_at).total_seconds())
        <= 86400
    ]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda row: abs(
            (created_at - row.received_at).total_seconds()
        ),
    )


@router.get("/overview")
def get_operations_overview(
    limit: int = Query(default=100, ge=1, le=300),
) -> dict[str, Any]:
    db = SessionLocal()
    try:
        now = datetime.now(UTC).replace(tzinfo=None)
        start_of_day = datetime.combine(now.date(), datetime.min.time())

        alerts = (
            db.query(AgentAlert)
            .order_by(AgentAlert.alert_id.desc())
            .limit(limit)
            .all()
        )
        execution_ids = [row.execution_id for row in alerts]
        decision_log_ids = [row.decision_log_id for row in alerts]

        executions = (
            db.query(AgentExecution)
            .filter(AgentExecution.execution_id.in_(execution_ids))
            .all()
            if execution_ids
            else []
        )
        decisions = (
            db.query(DecisionLog)
            .filter(DecisionLog.decision_log_id.in_(decision_log_ids))
            .all()
            if decision_log_ids
            else []
        )
        execution_map = {row.execution_id: row for row in executions}
        decision_map = {row.decision_log_id: row for row in decisions}

        messages = (
            db.query(SupplierMessage)
            .order_by(SupplierMessage.supplier_message_id.desc())
            .limit(limit)
            .all()
        )
        message_map = {
            row.supplier_message_id: row for row in messages
        }

        action_keys: set[str] = set()
        execution_parameters: dict[int, dict[str, Any]] = {}
        for execution in executions:
            parameters = _decode_json(execution.tool_parameters)
            execution_parameters[execution.execution_id] = parameters
            action_key = parameters.get("action_key")
            if action_key:
                action_keys.add(str(action_key))

        actions = (
            db.query(ERPAction)
            .filter(ERPAction.action_key.in_(action_keys))
            .all()
            if action_keys
            else []
        )
        action_map = {row.action_key: row for row in actions}
        supplier_delay_approvals = (
            db.query(ApprovalRequest)
            .filter(
                ApprovalRequest.scenario_name == "SupplierDelay",
                ApprovalRequest.request_key.like("%:SUPPLIER_DELAY"),
            )
            .all()
        )
        supplier_delay_approval_map = {
            row.request_key.removesuffix(":SUPPLIER_DELAY"): row
            for row in supplier_delay_approvals
        }
        price_approvals = (
            db.query(ApprovalRequest)
            .filter(
                ApprovalRequest.scenario_name == "PriceAnomaly",
                ApprovalRequest.request_key.like("%:PRICE"),
            )
            .all()
        )
        price_approval_map = {
            row.request_key.removesuffix(":PRICE"): row
            for row in price_approvals
        }
        demand_approvals = (
            db.query(ApprovalRequest)
            .filter(
                ApprovalRequest.scenario_name == "DemandSpike",
                ApprovalRequest.request_key.like("%:PO"),
            )
            .all()
        )
        demand_approval_map = {
            row.request_key.removesuffix(":PO"): row
            for row in demand_approvals
        }
        correlation_ids = {
            hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
            for key in action_keys
        }
        audit_rows = (
            db.query(AuditEvent)
            .filter(AuditEvent.correlation_id.in_(correlation_ids))
            .order_by(AuditEvent.audit_event_id)
            .all()
            if correlation_ids
            else []
        )
        audits_by_correlation: dict[str, list[AuditEvent]] = {}
        for row in audit_rows:
            audits_by_correlation.setdefault(
                row.correlation_id,
                [],
            ).append(row)

        purchase_query = db.query(
            PurchaseOrder,
            Product,
            Supplier,
        ).join(
            Product,
            Product.product_id == PurchaseOrder.product_id,
        ).join(
            Supplier,
            Supplier.supplier_id == PurchaseOrder.supplier_id,
        )
        purchase_rows = (
            exclude_legacy_demo_purchase_orders(purchase_query)
            .order_by(PurchaseOrder.purchase_order_id.desc())
            .all()
        )
        purchase_map = {
            purchase_order.purchase_order_id: (
                purchase_order,
                product,
                supplier,
            )
            for purchase_order, product, supplier in purchase_rows
        }
        outbound_rows = (
            db.query(OutboundEmail)
            .order_by(OutboundEmail.outbound_email_id.desc())
            .all()
        )
        outbound_by_order_id: dict[int, OutboundEmail] = {}
        outbound_by_id: dict[int, OutboundEmail] = {}
        for outbound in outbound_rows:
            outbound_by_id[outbound.outbound_email_id] = outbound
            if outbound.related_entity_type == "PurchaseOrder":
                outbound_by_order_id.setdefault(
                    int(outbound.related_entity_id),
                    outbound,
                )

        inventory_rows = (
            db.query(Inventory, Product, Warehouse)
            .outerjoin(
                Product,
                Product.product_id == Inventory.product_id,
            )
            .outerjoin(
                Warehouse,
                Warehouse.warehouse_id == Inventory.warehouse_id,
            )
            .order_by(Inventory.inventory_id)
            .all()
        )
        inventory_data = [
            _inventory_payload(inventory, product, warehouse)
            for inventory, product, warehouse in inventory_rows
        ]
        inventory_by_product: dict[int, list[dict[str, Any]]] = {}
        for item in inventory_data:
            inventory_by_product.setdefault(
                int(item["product_id"]),
                [],
            ).append(item)

        activities = []
        for alert in alerts:
            execution = execution_map.get(alert.execution_id)
            decision = decision_map.get(alert.decision_log_id)
            parameters = (
                execution_parameters.get(alert.execution_id, {})
                if execution
                else {}
            )
            action_key = str(parameters.get("action_key") or "")
            action = action_map.get(action_key)
            action_result = (
                _decode_json(action.result_json) if action else {}
            )
            current_parameters = action_result.get("tool_parameters")
            if isinstance(current_parameters, dict):
                parameters = current_parameters
            approval = supplier_delay_approval_map.get(action_key)
            price_approval = price_approval_map.get(action_key)
            demand_approval = demand_approval_map.get(action_key)
            correlation_id = (
                hashlib.sha256(action_key.encode("utf-8"))
                .hexdigest()[:32]
                if action_key
                else ""
            )
            related_audits = audits_by_correlation.get(
                correlation_id,
                [],
            )

            order_id = _order_id_from_parameters(parameters)
            order_tuple = purchase_map.get(order_id) if order_id else None
            order_data = (
                _purchase_order_payload(*order_tuple)
                if order_tuple
                else None
            )
            demand_selection: dict[str, Any] = {}
            if (
                demand_approval
                and demand_approval.status == "Pending"
                and order_tuple
                and not parameters.get("supplier_options")
            ):
                demand_selection = demand_spike_supplier_selection(
                    db,
                    order_tuple[0],
                )
            replacement_snapshot = parameters.get("replacement_purchase_order")
            replacement_id = (
                replacement_snapshot.get("purchase_order_id")
                if isinstance(replacement_snapshot, dict)
                else None
            )
            replacement_tuple = (
                purchase_map.get(int(replacement_id))
                if replacement_id is not None
                else None
            )
            replacement_order_data = (
                _purchase_order_payload(*replacement_tuple)
                if replacement_tuple
                else replacement_snapshot
                if isinstance(replacement_snapshot, dict)
                else None
            )
            outbound_email = (
                outbound_by_order_id.get(int(replacement_id))
                if replacement_id is not None
                else None
            )
            if outbound_email is None:
                supplier_email = parameters.get("supplier_email") or {}
                outbound_email_id = (
                    supplier_email.get("outbound_email_id")
                    if isinstance(supplier_email, dict)
                    else None
                )
                if outbound_email_id is not None:
                    outbound_email = outbound_by_id.get(
                        int(outbound_email_id)
                    )
            order_number = (
                order_data.get("order_number")
                if order_data
                else parameters.get("source_order_number")
                or parameters.get("order_number")
                or alert.source_reference
            )

            message_id = _supplier_message_id(related_audits)
            message = (
                message_map.get(message_id)
                if message_id is not None
                else None
            )
            if message is None:
                message = _fallback_supplier_message(
                    messages,
                    scenario_name=alert.scenario_name,
                    order_number=(
                        str(order_number) if order_number else None
                    ),
                    created_at=alert.created_at,
                )

            product_id = decision.product_id if decision else None
            activities.append(
                {
                    "alert": {
                        "alert_id": alert.alert_id,
                        "severity": alert.severity,
                        "title": alert.title,
                        "message": alert.message,
                        "status": alert.status,
                        "created_at": alert.created_at,
                    },
                    "mail": (
                        _message_payload(message) if message else None
                    ),
                    "order": order_data,
                    "agent": {
                        "execution_id": (
                            execution.execution_id
                            if execution
                            else None
                        ),
                        "decision_log_id": alert.decision_log_id,
                        "scenario_name": alert.scenario_name,
                        "decision": (
                            decision.decision if decision else None
                        ),
                        "reason": (
                            decision.reason if decision else None
                        ),
                        "reasoning": (
                            execution.reasoning
                            if execution
                            else None
                        ),
                        "confidence": (
                            execution.confidence
                            if execution
                            else None
                        ),
                        "priority": (
                            execution.priority
                            if execution
                            else None
                        ),
                        "tool_name": (
                            execution.tool_name
                            if execution
                            else None
                        ),
                        "tool_result": (
                            execution.tool_result
                            if execution
                            else alert.message
                        ),
                        "status": (
                            execution.execution_status
                            if execution
                            else alert.status
                        ),
                        "started_at": (
                            execution.started_at
                            if execution
                            else None
                        ),
                        "completed_at": (
                            execution.completed_at
                            if execution
                            else None
                        ),
                        "ai_insight": {
                            "scenario": alert.scenario_name,
                            "summary": (
                                decision.reason
                                if decision
                                else alert.message
                            ),
                            "confidence": (
                                execution.confidence
                                if execution
                                else None
                            ),
                            "priority": (
                                execution.priority
                                if execution
                                else None
                            ),
                            "recommendation": (
                                execution.tool_result
                                if execution
                                else alert.message
                            ),
                        },
                    },
                    "erp_action": (
                        {
                            "action_id": action.action_id,
                            "action_name": action.action_name,
                            "entity_type": action.entity_type,
                            "entity_id": action.entity_id,
                            "source_reference": (
                                action.source_reference
                            ),
                            "status": action.status,
                            "result": _decode_json(
                                action.result_json
                            ),
                            "completed_at": action.completed_at,
                        }
                        if action
                        else None
                    ),
                    "supplier_delay_approval": (
                        {
                            "approval_request_id": (
                                approval.approval_request_id
                            ),
                            "status": approval.status,
                            "reason": approval.reason,
                            "created_at": approval.created_at,
                            "resolved_at": approval.resolved_at,
                            "inventory_risk": parameters.get(
                                "inventory_risk"
                            ),
                            "decision_options": parameters.get(
                                "decision_options"
                            )
                            or [],
                            "alternative_suppliers": parameters.get(
                                "alternative_suppliers"
                            )
                            or [],
                            "recommended_supplier_id": parameters.get(
                                "recommended_supplier_id"
                            ),
                            "sender_verified": parameters.get(
                                "sender_verified"
                            ),
                            "sender_verification_warning": parameters.get(
                                "sender_verification_warning"
                            ),
                            "previous_delivery_date": parameters.get(
                                "previous_delivery_date"
                            ),
                            "proposed_delivery_date": parameters.get(
                                "proposed_delivery_date"
                            ) or parameters.get("new_delivery_date"),
                            "source_order_unchanged": parameters.get(
                                "source_order_unchanged"
                            ),
                            "legacy_preapproval_change": (
                                approval.status == "Pending"
                                and "source_order_unchanged"
                                not in parameters
                            ),
                            "resolved_choice": parameters.get(
                                "resolved_choice"
                            ),
                            "selected_supplier_id": parameters.get(
                                "selected_supplier_id"
                            ),
                            "replacement_purchase_order": parameters.get(
                                "replacement_purchase_order"
                            ) if replacement_order_data is None else replacement_order_data,
                            "supplier_email": (
                                {
                                    **(parameters.get("supplier_email") or {}),
                                    **(_outbound_email_payload(outbound_email) or {}),
                                }
                                if outbound_email or parameters.get("supplier_email")
                                else None
                            ),
                            "outbound_email": _outbound_email_payload(outbound_email),
                        }
                        if approval
                        else None
                    ),
                    "price_anomaly_approval": (
                        {
                            "approval_request_id": (
                                price_approval.approval_request_id
                            ),
                            "status": price_approval.status,
                            "reason": price_approval.reason,
                            "created_at": price_approval.created_at,
                            "resolved_at": price_approval.resolved_at,
                            "stored_unit_cost": parameters.get(
                                "stored_unit_cost"
                            ),
                            "proposed_unit_cost": parameters.get(
                                "proposed_unit_cost"
                            ),
                            "increase_percentage": parameters.get(
                                "increase_percentage"
                            ),
                            "decision_options": parameters.get(
                                "decision_options"
                            ) or [],
                            "alternative_suppliers": parameters.get(
                                "alternative_suppliers"
                            ) or [],
                            "recommended_supplier_id": parameters.get(
                                "recommended_supplier_id"
                            ),
                            "sender_verified": parameters.get(
                                "sender_verified"
                            ),
                            "sender_verification_warning": parameters.get(
                                "sender_verification_warning"
                            ),
                            "resolved_choice": parameters.get(
                                "resolved_choice"
                            ),
                            "replacement_purchase_order": (
                                replacement_order_data
                            ),
                            "supplier_email": (
                                {
                                    **(parameters.get("supplier_email") or {}),
                                    **(
                                        _outbound_email_payload(outbound_email)
                                        or {}
                                    ),
                                }
                                if outbound_email
                                or parameters.get("supplier_email")
                                else None
                            ),
                        }
                        if price_approval
                        else None
                    ),
                    "demand_spike_approval": (
                        {
                            "approval_request_id": (
                                demand_approval.approval_request_id
                            ),
                            "status": demand_approval.status,
                            "reason": demand_approval.reason,
                            "created_at": demand_approval.created_at,
                            "resolved_at": demand_approval.resolved_at,
                            "purchase_order": parameters.get(
                                "created_purchase_order"
                            ),
                            "supplier_name": parameters.get("supplier_name"),
                            "supplier_options": (
                                parameters.get("supplier_options")
                                or demand_selection.get("supplier_options")
                                or []
                            ),
                            "recommended_supplier_id": (
                                parameters.get("recommended_supplier_id")
                                or demand_selection.get(
                                    "recommended_supplier_id"
                                )
                            ),
                            "ai_insight": (
                                parameters.get("ai_insight")
                                or demand_selection.get("ai_insight")
                            ),
                            "selected_supplier_id": parameters.get(
                                "selected_supplier_id"
                            ),
                            "selected_supplier_name": parameters.get(
                                "selected_supplier_name"
                            ),
                            "supplier_email": (
                                {
                                    **(parameters.get("supplier_email") or {}),
                                    **(
                                        _outbound_email_payload(outbound_email)
                                        or {}
                                    ),
                                }
                                if outbound_email
                                or parameters.get("supplier_email")
                                else None
                            ),
                            "resolved_choice": parameters.get(
                                "resolved_choice"
                            ),
                        }
                        if demand_approval
                        else None
                    ),
                    "sql_effects": [
                        _audit_payload(row)
                        for row in related_audits
                        if row.event_type != "ERPActionRecorded"
                    ],
                    "current_inventory": (
                        inventory_by_product.get(product_id, [])
                        if product_id is not None
                        else []
                    ),
                    "workflow": (
                        _supplier_delay_workflow(
                            message=message,
                            approval=approval,
                            source_order=order_data,
                            replacement_order=replacement_order_data,
                            outbound_email=outbound_email,
                        )
                        if alert.scenario_name == "SupplierDelay"
                        else []
                    ),
                }
            )

        pending_approvals = (
            db.query(ApprovalRequest)
            .filter(ApprovalRequest.status == "Pending")
            .count()
        )
        actions_today = (
            db.query(AgentExecution)
            .filter(AgentExecution.started_at >= start_of_day)
            .count()
        )
        processed_emails_today = (
            db.query(SupplierMessage)
            .filter(
                SupplierMessage.processing_status.in_(
                    (
                        "Processed",
                        "PendingApproval",
                        "AcceptedDelay",
                        "RejectedDelay",
                        "ApprovedAlternative",
                        "AcceptedPrice",
                        "RejectedPrice",
                    )
                ),
                SupplierMessage.processed_at >= start_of_day,
            )
            .count()
        )
        alerts_today = (
            db.query(AgentAlert)
            .filter(AgentAlert.created_at >= start_of_day)
            .count()
        )
        latest_rule_run = (
            db.query(RuleRun)
            .order_by(RuleRun.rule_run_id.desc())
            .first()
        )

        purchase_orders = [
            _purchase_order_payload(purchase_order, product, supplier)
            for purchase_order, product, supplier in purchase_rows
        ]

        return {
            "success": True,
            "generated_at": now,
            "database": {
                "status": "Connected",
                "dialect": engine.dialect.name,
            },
            "services": {
                "mail_listener": {
                    "status": (
                        "Running"
                        if settings.mail_poll_enabled
                        and email_listener_is_configured()
                        else (
                            "Disabled"
                            if not settings.mail_poll_enabled
                            else "NotConfigured"
                        )
                    ),
                    "poll_seconds": max(
                        int(settings.mail_poll_seconds),
                        10,
                    ),
                },
                "rule_engine": {
                    "status": (
                        "Running" if settings.rule_poll_enabled else "Disabled"
                    ),
                    "poll_minutes": max(int(settings.rule_poll_minutes), 1),
                    "last_run_status": (
                        latest_rule_run.status if latest_rule_run else None
                    ),
                    "last_run_at": (
                        latest_rule_run.completed_at
                        if latest_rule_run
                        else None
                    ),
                },
            },
            "metrics": {
                "actions_today": actions_today,
                "processed_emails_today": processed_emails_today,
                "pending_approvals": pending_approvals,
                "critical_stock_threshold": (
                    settings.low_stock_threshold
                ),
                "critical_stock_count": sum(
                    1 for row in inventory_data if row["is_critical"]
                ),
                "alerts_today": alerts_today,
            },
            "activities": activities,
            "messages": [
                _message_payload(message) for message in messages
            ],
            "inventory": inventory_data,
            "purchase_orders": purchase_orders,
            "approvals": [
                {
                    "approval_request_id": row.approval_request_id,
                    "scenario_name": row.scenario_name,
                    "action_name": row.action_name,
                    "entity_type": row.entity_type,
                    "entity_id": row.entity_id,
                    "source_reference": row.source_reference,
                    "status": row.status,
                    "reason": row.reason,
                    "created_at": row.created_at,
                    "resolved_at": row.resolved_at,
                }
                for row in (
                    db.query(ApprovalRequest)
                    .order_by(ApprovalRequest.approval_request_id.desc())
                    .limit(limit)
                    .all()
                )
            ],
        }
    finally:
        db.close()
