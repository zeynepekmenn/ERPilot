import hashlib
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy.orm import Session

from backend.models.customer import Customer
from backend.models.inventory import Inventory
from backend.models.order_item import OrderItem
from backend.models.price_proposal import PriceProposal
from backend.models.product import Product
from backend.models.product_supplier import ProductSupplier
from backend.models.purchase_order import PurchaseOrder
from backend.models.sales_order import SalesOrder
from backend.models.stock_movement import StockMovement
from backend.models.supplier import Supplier
from backend.models.warehouse import Warehouse
from backend.models.base import utc_now
from backend.services.audit_service import (
    json_payload,
    new_correlation_id,
    record_audit_event,
)

MONEY = Decimal("0.01")


def _decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value)).quantize(
            MONEY,
            rounding=ROUND_HALF_UP,
        )
    except (TypeError, ValueError, ArithmeticError) as exc:
        raise ValueError(f"Invalid monetary value: {value}") from exc


def _active_supplier(db: Session, supplier_id: int) -> Supplier:
    supplier = db.get(Supplier, supplier_id)
    if supplier is None or not supplier.is_active:
        raise ValueError("Active supplier could not be found.")
    return supplier


def _active_product(db: Session, product_id: int) -> Product:
    product = db.get(Product, product_id)
    if product is None or not product.is_active:
        raise ValueError("Active product could not be found.")
    return product


def _active_warehouse(db: Session, warehouse_id: int) -> Warehouse:
    warehouse = db.get(Warehouse, warehouse_id)
    if warehouse is None or not warehouse.is_active:
        raise ValueError("Active warehouse could not be found.")
    return warehouse


def create_supplier(
    db: Session,
    *,
    supplier_name: str,
    contact_name: str | None,
    email: str,
    phone: str | None,
    lead_time_days: int,
    actor: str,
    source: str,
    correlation_id: str | None = None,
) -> Supplier:
    correlation_id = correlation_id or new_correlation_id()
    normalized_email = email.strip().lower()
    existing = (
        db.query(Supplier)
        .filter(Supplier.email == normalized_email)
        .first()
    )
    if existing is not None:
        raise ValueError("A supplier with this email already exists.")

    supplier = Supplier(
        supplier_name=supplier_name.strip(),
        contact_name=contact_name.strip() if contact_name else None,
        email=normalized_email,
        phone=phone.strip() if phone else None,
        lead_time_days=max(int(lead_time_days), 0),
        is_active=True,
    )
    db.add(supplier)
    db.flush()
    record_audit_event(
        db,
        correlation_id=correlation_id,
        event_type="SupplierCreated",
        entity_type="Supplier",
        entity_id=supplier.supplier_id,
        operation="INSERT",
        actor=actor,
        source=source,
        source_reference=normalized_email,
        after={
            "supplier_id": supplier.supplier_id,
            "supplier_name": supplier.supplier_name,
            "email": supplier.email,
            "lead_time_days": supplier.lead_time_days,
            "is_active": supplier.is_active,
        },
    )
    return supplier


def create_customer(
    db: Session,
    *,
    customer_name: str,
    customer_type: str,
    email: str | None,
    phone: str | None,
    city: str | None,
    country: str,
    actor: str,
    source: str,
    correlation_id: str | None = None,
) -> Customer:
    correlation_id = correlation_id or new_correlation_id()
    normalized_email = email.strip().lower() if email else None
    if normalized_email:
        existing = (
            db.query(Customer)
            .filter(Customer.email == normalized_email)
            .first()
        )
        if existing is not None:
            raise ValueError("A customer with this email already exists.")

    customer = Customer(
        customer_name=customer_name.strip(),
        customer_type=customer_type.strip(),
        email=normalized_email,
        phone=phone.strip() if phone else None,
        city=city.strip() if city else None,
        country=country.strip(),
        is_active=True,
    )
    db.add(customer)
    db.flush()
    record_audit_event(
        db,
        correlation_id=correlation_id,
        event_type="CustomerCreated",
        entity_type="Customer",
        entity_id=customer.customer_id,
        operation="INSERT",
        actor=actor,
        source=source,
        source_reference=normalized_email,
        after={
            "customer_id": customer.customer_id,
            "customer_name": customer.customer_name,
            "customer_type": customer.customer_type,
            "email": customer.email,
        },
    )
    return customer


def create_warehouse(
    db: Session,
    *,
    warehouse_name: str,
    city: str,
    country: str,
    actor: str,
    source: str,
    correlation_id: str | None = None,
) -> Warehouse:
    correlation_id = correlation_id or new_correlation_id()
    warehouse = Warehouse(
        warehouse_name=warehouse_name.strip(),
        city=city.strip(),
        country=country.strip(),
        is_active=True,
    )
    db.add(warehouse)
    db.flush()
    record_audit_event(
        db,
        correlation_id=correlation_id,
        event_type="WarehouseCreated",
        entity_type="Warehouse",
        entity_id=warehouse.warehouse_id,
        operation="INSERT",
        actor=actor,
        source=source,
        source_reference=warehouse.warehouse_name,
        after={
            "warehouse_id": warehouse.warehouse_id,
            "warehouse_name": warehouse.warehouse_name,
            "city": warehouse.city,
            "country": warehouse.country,
        },
    )
    return warehouse


def create_product(
    db: Session,
    *,
    supplier_id: int,
    sku: str,
    product_name: str,
    category: str,
    unit_price: Any,
    reorder_level: int,
    actor: str,
    source: str,
    correlation_id: str | None = None,
) -> Product:
    correlation_id = correlation_id or new_correlation_id()
    _active_supplier(db, supplier_id)
    normalized_sku = sku.strip().upper()
    existing = (
        db.query(Product)
        .filter(Product.sku == normalized_sku)
        .first()
    )
    if existing is not None:
        raise ValueError("A product with this SKU already exists.")

    product = Product(
        supplier_id=supplier_id,
        sku=normalized_sku,
        product_name=product_name.strip(),
        category=category.strip(),
        unit_price=_decimal(unit_price),
        reorder_level=max(int(reorder_level), 0),
        is_active=True,
    )
    db.add(product)
    db.flush()
    record_audit_event(
        db,
        correlation_id=correlation_id,
        event_type="ProductCreated",
        entity_type="Product",
        entity_id=product.product_id,
        operation="INSERT",
        actor=actor,
        source=source,
        source_reference=product.sku,
        after={
            "product_id": product.product_id,
            "supplier_id": product.supplier_id,
            "sku": product.sku,
            "product_name": product.product_name,
            "unit_price": product.unit_price,
            "reorder_level": product.reorder_level,
        },
    )
    return product


def upsert_product_supplier(
    db: Session,
    *,
    product_id: int,
    supplier_id: int,
    unit_cost: Any,
    lead_time_days: int | None,
    minimum_order_quantity: int,
    is_preferred: bool,
    actor: str,
    source: str,
    correlation_id: str | None = None,
) -> ProductSupplier:
    correlation_id = correlation_id or new_correlation_id()
    _active_product(db, product_id)
    supplier = _active_supplier(db, supplier_id)
    offer = (
        db.query(ProductSupplier)
        .filter(
            ProductSupplier.product_id == product_id,
            ProductSupplier.supplier_id == supplier_id,
        )
        .with_for_update()
        .first()
    )
    before = None
    operation = "INSERT"
    if offer is None:
        offer = ProductSupplier(
            product_id=product_id,
            supplier_id=supplier_id,
        )
        db.add(offer)
    else:
        operation = "UPDATE"
        before = {
            "unit_cost": offer.unit_cost,
            "lead_time_days": offer.lead_time_days,
            "minimum_order_quantity": offer.minimum_order_quantity,
            "is_approved": offer.is_approved,
            "is_preferred": offer.is_preferred,
        }

    offer.unit_cost = _decimal(unit_cost)
    offer.lead_time_days = (
        max(int(lead_time_days), 0)
        if lead_time_days is not None
        else supplier.lead_time_days
    )
    offer.minimum_order_quantity = max(
        int(minimum_order_quantity),
        1,
    )
    offer.is_approved = True
    offer.is_preferred = bool(is_preferred)
    db.flush()
    record_audit_event(
        db,
        correlation_id=correlation_id,
        event_type="ProductSupplierOfferUpserted",
        entity_type="ProductSupplier",
        entity_id=offer.product_supplier_id,
        operation=operation,
        actor=actor,
        source=source,
        source_reference=f"{product_id}:{supplier_id}",
        before=before,
        after={
            "product_id": offer.product_id,
            "supplier_id": offer.supplier_id,
            "unit_cost": offer.unit_cost,
            "lead_time_days": offer.lead_time_days,
            "minimum_order_quantity": offer.minimum_order_quantity,
            "is_approved": offer.is_approved,
            "is_preferred": offer.is_preferred,
        },
    )
    return offer


def adjust_inventory(
    db: Session,
    *,
    product_id: int,
    warehouse_id: int,
    quantity_delta: int,
    reserved_delta: int,
    reason: str,
    reference: str,
    actor: str,
    source: str,
    correlation_id: str | None = None,
) -> Inventory:
    if quantity_delta == 0 and reserved_delta == 0:
        raise ValueError("At least one inventory delta must be non-zero.")
    correlation_id = correlation_id or new_correlation_id()
    _active_product(db, product_id)
    _active_warehouse(db, warehouse_id)
    inventory = (
        db.query(Inventory)
        .filter(
            Inventory.product_id == product_id,
            Inventory.warehouse_id == warehouse_id,
        )
        .with_for_update()
        .first()
    )
    if inventory is None:
        if quantity_delta < 0 or reserved_delta < 0:
            raise ValueError("Inventory cannot start with a negative delta.")
        inventory = Inventory(
            product_id=product_id,
            warehouse_id=warehouse_id,
            quantity_on_hand=0,
            reserved_quantity=0,
        )
        db.add(inventory)
        db.flush()

    before = {
        "quantity_on_hand": inventory.quantity_on_hand,
        "reserved_quantity": inventory.reserved_quantity,
    }
    new_on_hand = inventory.quantity_on_hand + int(quantity_delta)
    new_reserved = inventory.reserved_quantity + int(reserved_delta)
    if new_on_hand < 0:
        raise ValueError("Quantity on hand cannot be negative.")
    if new_reserved < 0:
        raise ValueError("Reserved quantity cannot be negative.")
    if new_reserved > new_on_hand:
        raise ValueError("Reserved quantity cannot exceed quantity on hand.")

    inventory.quantity_on_hand = new_on_hand
    inventory.reserved_quantity = new_reserved
    inventory.last_updated = utc_now()
    movement = StockMovement(
        product_id=product_id,
        warehouse_id=warehouse_id,
        movement_type=(
            "Receipt"
            if quantity_delta > 0 and reserved_delta == 0
            else "InventoryAdjustment"
        ),
        quantity=int(quantity_delta),
        reference_type="InventoryAdjustment",
        notes=json_payload(
            {
                "reference": reference,
                "reason": reason,
                "actor": actor,
                "source": source,
                "correlation_id": correlation_id,
                "before": before,
                "after": {
                    "quantity_on_hand": new_on_hand,
                    "reserved_quantity": new_reserved,
                },
            }
        ),
    )
    db.add(movement)
    db.flush()
    movement.reference_id = movement.stock_movement_id
    record_audit_event(
        db,
        correlation_id=correlation_id,
        event_type="InventoryAdjusted",
        entity_type="Inventory",
        entity_id=inventory.inventory_id,
        operation="UPDATE",
        actor=actor,
        source=source,
        source_reference=reference,
        before=before,
        after={
            "quantity_on_hand": new_on_hand,
            "reserved_quantity": new_reserved,
        },
        metadata={
            "stock_movement_id": movement.stock_movement_id,
            "quantity_delta": quantity_delta,
            "reserved_delta": reserved_delta,
            "reason": reason,
        },
    )
    return inventory


def create_completed_sale(
    db: Session,
    *,
    order_number: str,
    customer_id: int,
    warehouse_id: int,
    items: list[dict[str, Any]],
    occurred_at: datetime | None,
    use_reserved_stock: bool,
    actor: str,
    source: str,
    correlation_id: str | None = None,
) -> tuple[SalesOrder, bool]:
    correlation_id = correlation_id or new_correlation_id()
    normalized_order_number = order_number.strip().upper()
    existing = (
        db.query(SalesOrder)
        .filter(SalesOrder.order_number == normalized_order_number)
        .first()
    )
    if existing is not None:
        return existing, True
    customer = db.get(Customer, customer_id)
    if customer is None or not customer.is_active:
        raise ValueError("Active customer could not be found.")
    _active_warehouse(db, warehouse_id)
    if not items:
        raise ValueError("A sale must contain at least one item.")

    grouped: dict[int, dict[str, Any]] = {}
    for item in items:
        product_id = int(item["product_id"])
        quantity = int(item["quantity"])
        if quantity <= 0:
            raise ValueError("Sale item quantity must be positive.")
        current = grouped.setdefault(
            product_id,
            {
                "product_id": product_id,
                "quantity": 0,
                "unit_price": item.get("unit_price"),
            },
        )
        current["quantity"] += quantity
        if item.get("unit_price") is not None:
            current["unit_price"] = item["unit_price"]

    inventory_rows: dict[int, Inventory] = {}
    products: dict[int, Product] = {}
    for product_id in sorted(grouped):
        product = _active_product(db, product_id)
        inventory = (
            db.query(Inventory)
            .filter(
                Inventory.product_id == product_id,
                Inventory.warehouse_id == warehouse_id,
            )
            .with_for_update()
            .first()
        )
        if inventory is None:
            raise ValueError(
                f"No inventory record exists for product {product_id}."
            )
        requested = int(grouped[product_id]["quantity"])
        sellable = (
            inventory.quantity_on_hand
            if use_reserved_stock
            else inventory.quantity_on_hand
            - inventory.reserved_quantity
        )
        if requested > sellable:
            raise ValueError(
                f"Insufficient stock for product {product_id}: "
                f"requested {requested}, available {sellable}."
            )
        products[product_id] = product
        inventory_rows[product_id] = inventory

    sales_order = SalesOrder(
        order_number=normalized_order_number,
        customer_id=customer_id,
        order_date=occurred_at or utc_now(),
        status="Completed",
        total_amount=Decimal(0),
    )
    db.add(sales_order)
    db.flush()

    total_amount = Decimal(0)
    movement_ids: list[int] = []
    for product_id, item in grouped.items():
        product = products[product_id]
        inventory = inventory_rows[product_id]
        quantity = int(item["quantity"])
        unit_price = _decimal(
            item["unit_price"]
            if item["unit_price"] is not None
            else product.unit_price
        )
        line_total = _decimal(unit_price * Decimal(quantity))
        total_amount += line_total
        db.add(
            OrderItem(
                sales_order_id=sales_order.sales_order_id,
                product_id=product_id,
                quantity=quantity,
                unit_price=unit_price,
                line_total=line_total,
            )
        )
        before = {
            "quantity_on_hand": inventory.quantity_on_hand,
            "reserved_quantity": inventory.reserved_quantity,
        }
        inventory.quantity_on_hand -= quantity
        if use_reserved_stock:
            inventory.reserved_quantity = max(
                inventory.reserved_quantity - quantity,
                0,
            )
        inventory.last_updated = utc_now()
        after = {
            "quantity_on_hand": inventory.quantity_on_hand,
            "reserved_quantity": inventory.reserved_quantity,
        }
        movement = StockMovement(
            product_id=product_id,
            warehouse_id=warehouse_id,
            movement_type="Sale",
            quantity=-quantity,
            reference_type="SalesOrder",
            reference_id=sales_order.sales_order_id,
            notes=json_payload(
                {
                    "order_number": normalized_order_number,
                    "actor": actor,
                    "source": source,
                    "correlation_id": correlation_id,
                    "before": before,
                    "after": after,
                }
            ),
        )
        db.add(movement)
        db.flush()
        movement_ids.append(movement.stock_movement_id)
        record_audit_event(
            db,
            correlation_id=correlation_id,
            event_type="SaleInventoryIssued",
            entity_type="Inventory",
            entity_id=inventory.inventory_id,
            operation="UPDATE",
            actor=actor,
            source=source,
            source_reference=normalized_order_number,
            before=before,
            after=after,
            metadata={
                "sales_order_id": sales_order.sales_order_id,
                "stock_movement_id": movement.stock_movement_id,
                "product_id": product_id,
                "quantity": quantity,
            },
        )

    sales_order.total_amount = _decimal(total_amount)
    db.flush()
    record_audit_event(
        db,
        correlation_id=correlation_id,
        event_type="CompletedSaleRecorded",
        entity_type="SalesOrder",
        entity_id=sales_order.sales_order_id,
        operation="INSERT",
        actor=actor,
        source=source,
        source_reference=normalized_order_number,
        after={
            "sales_order_id": sales_order.sales_order_id,
            "order_number": sales_order.order_number,
            "customer_id": customer_id,
            "warehouse_id": warehouse_id,
            "status": sales_order.status,
            "total_amount": sales_order.total_amount,
            "order_date": sales_order.order_date,
            "items": list(grouped.values()),
        },
        metadata={"stock_movement_ids": movement_ids},
    )
    return sales_order, False


def create_purchase_order(
    db: Session,
    *,
    order_number: str,
    product_id: int,
    supplier_id: int,
    quantity: int,
    unit_cost: Any,
    status: str,
    order_date: datetime | None,
    expected_delivery_date: datetime | None,
    actor: str,
    source: str,
    correlation_id: str | None = None,
) -> tuple[PurchaseOrder, bool]:
    correlation_id = correlation_id or new_correlation_id()
    normalized_order_number = order_number.strip().upper()
    existing = (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.order_number == normalized_order_number)
        .first()
    )
    if existing is not None:
        return existing, True
    _active_product(db, product_id)
    _active_supplier(db, supplier_id)
    final_quantity = int(quantity)
    if final_quantity <= 0:
        raise ValueError("Purchase-order quantity must be positive.")
    final_unit_cost = _decimal(unit_cost)
    if final_unit_cost <= 0:
        raise ValueError("Purchase-order unit cost must be positive.")
    allowed_statuses = {
        "PendingApproval",
        "Approved",
        "Ordered",
        "Shipped",
    }
    if status not in allowed_statuses:
        raise ValueError(
            "Purchase-order status must be PendingApproval, Approved, "
            "Ordered or Shipped."
        )

    purchase_order = PurchaseOrder(
        order_number=normalized_order_number,
        product_id=product_id,
        supplier_id=supplier_id,
        quantity=final_quantity,
        unit_cost=final_unit_cost,
        total_amount=_decimal(
            final_unit_cost * Decimal(final_quantity)
        ),
        status=status,
        order_date=order_date or utc_now(),
        expected_delivery_date=expected_delivery_date,
        created_by=actor[:50],
    )
    db.add(purchase_order)
    db.flush()
    record_audit_event(
        db,
        correlation_id=correlation_id,
        event_type="PurchaseOrderCreated",
        entity_type="PurchaseOrder",
        entity_id=purchase_order.purchase_order_id,
        operation="INSERT",
        actor=actor,
        source=source,
        source_reference=normalized_order_number,
        after={
            "purchase_order_id": purchase_order.purchase_order_id,
            "order_number": purchase_order.order_number,
            "product_id": product_id,
            "supplier_id": supplier_id,
            "quantity": final_quantity,
            "unit_cost": final_unit_cost,
            "total_amount": purchase_order.total_amount,
            "status": status,
            "expected_delivery_date": expected_delivery_date,
        },
    )
    return purchase_order, False


def create_price_proposal(
    db: Session,
    *,
    proposal_key: str,
    purchase_order_id: int,
    proposed_unit_cost: Any,
    old_unit_cost: Any | None,
    currency: str,
    effective_date: datetime | None,
    source: str,
    source_reference: str | None,
    actor: str,
    correlation_id: str | None = None,
) -> tuple[PriceProposal, bool]:
    correlation_id = correlation_id or new_correlation_id()
    normalized_key = hashlib.sha256(
        proposal_key.strip().encode("utf-8")
    ).hexdigest()
    existing = (
        db.query(PriceProposal)
        .filter(PriceProposal.proposal_key == normalized_key)
        .first()
    )
    if existing is not None:
        return existing, True
    purchase_order = (
        db.query(PurchaseOrder)
        .filter(PurchaseOrder.purchase_order_id == purchase_order_id)
        .with_for_update()
        .first()
    )
    if purchase_order is None:
        raise ValueError("Purchase order could not be found.")
    if purchase_order.status in {"Cancelled", "Rejected", "Delivered"}:
        raise ValueError(
            "A price proposal cannot target a closed purchase order."
        )
    stored_cost = _decimal(purchase_order.unit_cost)
    if old_unit_cost is not None:
        supplied_cost = _decimal(old_unit_cost)
        if supplied_cost != stored_cost:
            raise ValueError(
                "The supplied old unit cost does not match the ERP "
                "purchase-order cost."
            )
    proposed_cost = _decimal(proposed_unit_cost)
    if proposed_cost <= 0:
        raise ValueError("Proposed unit cost must be positive.")
    increase_percentage = (
        (proposed_cost - stored_cost)
        / stored_cost
        * Decimal(100)
    ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    proposal = PriceProposal(
        proposal_key=normalized_key,
        purchase_order_id=purchase_order.purchase_order_id,
        supplier_id=purchase_order.supplier_id,
        old_unit_cost=stored_cost,
        proposed_unit_cost=proposed_cost,
        increase_percentage=increase_percentage,
        currency=(currency.strip().upper() or "TRY")[:10],
        effective_date=effective_date,
        source=source[:80],
        source_reference=(
            source_reference[:200] if source_reference else None
        ),
        status="Received",
    )
    db.add(proposal)
    db.flush()
    record_audit_event(
        db,
        correlation_id=correlation_id,
        event_type="SupplierPriceProposalReceived",
        entity_type="PriceProposal",
        entity_id=proposal.price_proposal_id,
        operation="INSERT",
        actor=actor,
        source=source,
        source_reference=source_reference,
        after={
            "price_proposal_id": proposal.price_proposal_id,
            "purchase_order_id": purchase_order.purchase_order_id,
            "order_number": purchase_order.order_number,
            "supplier_id": purchase_order.supplier_id,
            "old_unit_cost": stored_cost,
            "proposed_unit_cost": proposed_cost,
            "increase_percentage": increase_percentage,
            "currency": proposal.currency,
            "effective_date": effective_date,
            "status": proposal.status,
        },
    )
    return proposal, False
