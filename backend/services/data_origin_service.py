from sqlalchemy.orm import Query

from backend.config import settings
from backend.models.purchase_order import PurchaseOrder
from backend.models.sales_order import SalesOrder

LEGACY_DEMO_SALES_ORDERS = (
    "SO-DEMAND-SPIKE-001",
    "SO-SUPPLIER-DELAY-DEMAND",
    "SO-EMAIL-DELAY-DEMAND",
)
LEGACY_DEMO_PURCHASE_ORDERS = (
    "PO-2026-99001",
    "PO-2026-99101",
    "PO-2026-99102",
    "PO-2026-99103",
    "PO-2026-99201",
)
LEGACY_DEMO_CREATORS = (
    "ERPilotScenario",
    "EmailScenarioTest",
)


def exclude_legacy_demo_sales(query: Query) -> Query:
    if settings.include_legacy_demo_data:
        return query
    return query.filter(
        SalesOrder.order_number.not_in(LEGACY_DEMO_SALES_ORDERS)
    )


def exclude_legacy_demo_purchase_orders(query: Query) -> Query:
    if settings.include_legacy_demo_data:
        return query
    return query.filter(
        PurchaseOrder.order_number.not_in(
            LEGACY_DEMO_PURCHASE_ORDERS
        ),
        PurchaseOrder.created_by.not_in(LEGACY_DEMO_CREATORS),
    )
