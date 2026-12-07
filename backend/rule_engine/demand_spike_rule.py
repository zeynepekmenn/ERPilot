from datetime import UTC, datetime, timedelta

from sqlalchemy import case as sql_case
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.database.database import engine
from backend.config import settings
from backend.models.inventory import Inventory
from backend.models.order_item import OrderItem
from backend.models.product import Product
from backend.models.sales_order import SalesOrder
from backend.services.data_origin_service import (
    exclude_legacy_demo_sales,
)

LOOKBACK_HOURS = 48
DEMAND_STATUSES = (
    "Completed",
    "Delivered",
    "Shipped",
)


def check_demand_spike(
    product_ids: list[int] | None = None,
) -> list[dict]:
    session = Session(engine)
    critical_cases = []

    try:
        observed_at = datetime.now(UTC).replace(tzinfo=None)
        start_date = observed_at - timedelta(hours=LOOKBACK_HOURS)

        recent_sales_query = (
            session.query(
                OrderItem.product_id.label("product_id"),
                func.sum(OrderItem.quantity).label("recent_sales"),
                func.max(SalesOrder.sales_order_id).label(
                    "latest_sales_order_id"
                ),
            )
            .join(
                SalesOrder,
                SalesOrder.sales_order_id == OrderItem.sales_order_id,
            )
            .filter(
                SalesOrder.order_date >= start_date,
                SalesOrder.status.in_(DEMAND_STATUSES),
            )
        )
        if product_ids:
            recent_sales_query = recent_sales_query.filter(
                OrderItem.product_id.in_(product_ids)
            )
        recent_sales_subquery = (
            exclude_legacy_demo_sales(recent_sales_query)
            .group_by(OrderItem.product_id)
            .subquery()
        )

        inventory_query = (
            session.query(
                Inventory.product_id.label("product_id"),
                func.sum(
                    sql_case(
                        (
                            Inventory.quantity_on_hand
                            - Inventory.reserved_quantity
                            > 0,
                            Inventory.quantity_on_hand
                            - Inventory.reserved_quantity,
                        ),
                        else_=0,
                    )
                ).label("current_stock"),
            )
        )
        if product_ids:
            inventory_query = inventory_query.filter(
                Inventory.product_id.in_(product_ids)
            )
        inventory_subquery = (
            inventory_query.group_by(Inventory.product_id).subquery()
        )

        results_query = (
            session.query(
                Product.product_id,
                Product.product_name,
                func.coalesce(
                    recent_sales_subquery.c.recent_sales,
                    0,
                ).label("recent_sales"),
                func.coalesce(
                    inventory_subquery.c.current_stock,
                    0,
                ).label("current_stock"),
                recent_sales_subquery.c.latest_sales_order_id,
            )
            .outerjoin(
                recent_sales_subquery,
                recent_sales_subquery.c.product_id == Product.product_id,
            )
            .outerjoin(
                inventory_subquery,
                inventory_subquery.c.product_id == Product.product_id,
            )
        )
        results_query = results_query.filter(Product.is_active == 1)
        if product_ids:
            results_query = results_query.filter(
                Product.product_id.in_(product_ids)
            )
        results = results_query.all()

        for result in results:
            recent_sales = int(result.recent_sales or 0)
            current_stock = max(int(result.current_stock or 0), 0)

            if (
                recent_sales >= settings.demand_spike_threshold
                and current_stock <= settings.low_stock_threshold
            ):
                critical_cases.append(
                    {
                        "rule_type": "DemandSpike",
                        "severity": "Critical",
                        "product_id": result.product_id,
                        "product_name": result.product_name,
                        "recent_sales": recent_sales,
                        "current_stock": current_stock,
                        "lookback_hours": LOOKBACK_HOURS,
                        "window_start": start_date,
                        "observed_at": observed_at,
                        "latest_sales_order_id": (
                            result.latest_sales_order_id
                        ),
                        "source_reference": (
                            f"SalesOrder:{result.latest_sales_order_id}"
                        ),
                        "reason": (
                            f"Product sold {recent_sales} units in the last "
                            f"{LOOKBACK_HOURS} hours while current stock is "
                            f"only {current_stock}."
                        ),
                    }
                )

        print("=" * 60)
        print("DEMAND SPIKE RULE RESULTS")
        print("=" * 60)

        if not critical_cases:
            print("No critical demand spike detected.")
        else:
            for case in critical_cases:
                print(f"Product ID: {case['product_id']}")
                print(f"Product Name: {case['product_name']}")
                print(
                    f"Sales in last {case['lookback_hours']} hours: "
                    f"{case['recent_sales']}"
                )
                print(f"Current Stock: {case['current_stock']}")
                print("Status: CRITICAL")
                print("-" * 60)

        return critical_cases

    except Exception as exc:
        print(f"Demand spike rule error: {exc}")
        raise

    finally:
        session.close()


if __name__ == "__main__":
    detected_cases = check_demand_spike()
    print(f"Returned critical cases: {len(detected_cases)}")
