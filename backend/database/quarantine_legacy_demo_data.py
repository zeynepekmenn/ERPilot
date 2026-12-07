import argparse

from backend.database.database import SessionLocal
from backend.models.purchase_order import PurchaseOrder
from backend.models.sales_order import SalesOrder
from backend.services.audit_service import (
    new_correlation_id,
    record_audit_event,
)
from backend.services.data_origin_service import (
    LEGACY_DEMO_CREATORS,
    LEGACY_DEMO_PURCHASE_ORDERS,
    LEGACY_DEMO_SALES_ORDERS,
)


def quarantine_legacy_demo_data(*, apply_changes: bool) -> None:
    """Report or quarantine known legacy scenario transactions."""

    db = SessionLocal()
    try:
        sales_orders = (
            db.query(SalesOrder)
            .filter(
                SalesOrder.order_number.in_(
                    LEGACY_DEMO_SALES_ORDERS
                )
            )
            .all()
        )
        purchase_orders = (
            db.query(PurchaseOrder)
            .filter(
                (
                    PurchaseOrder.order_number.in_(
                        LEGACY_DEMO_PURCHASE_ORDERS
                    )
                )
                | (
                    PurchaseOrder.created_by.in_(
                        LEGACY_DEMO_CREATORS
                    )
                )
                | (
                    PurchaseOrder.created_by.like(
                        "ERPilot:DemandSpike:%"
                    )
                    & ~PurchaseOrder.created_by.like(
                        "ERPilot:DemandSpike:REAL:%"
                    )
                )
                | (
                    PurchaseOrder.created_by.like(
                        "ERPilot:SupplierDelay:%"
                    )
                    & ~PurchaseOrder.created_by.like(
                        "ERPilot:SupplierDelay:REAL:%"
                    )
                )
            )
            .all()
        )

        print("=" * 60)
        print("LEGACY DEMO TRANSACTION REPORT")
        print("=" * 60)
        print(f"SalesOrders: {len(sales_orders)}")
        for row in sales_orders:
            print(f"  {row.order_number} | {row.status}")
        print(f"PurchaseOrders: {len(purchase_orders)}")
        for row in purchase_orders:
            print(
                f"  {row.order_number} | {row.status} | "
                f"{row.created_by}"
            )

        if not apply_changes:
            print("-" * 60)
            print("Dry run only. No database row was changed.")
            print(
                "To quarantine these rows, run again with --apply."
            )
            return

        correlation_id = new_correlation_id()
        for row in sales_orders:
            previous_status = row.status
            row.status = "ExcludedDemo"
            record_audit_event(
                db,
                correlation_id=correlation_id,
                event_type="LegacyDemoTransactionQuarantined",
                entity_type="SalesOrder",
                entity_id=row.sales_order_id,
                operation="UPDATE",
                actor="ERPilotMigration",
                source="ManualMigration",
                source_reference=row.order_number,
                before={"status": previous_status},
                after={"status": row.status},
            )
        for row in purchase_orders:
            previous_status = row.status
            row.status = "ExcludedDemo"
            record_audit_event(
                db,
                correlation_id=correlation_id,
                event_type="LegacyDemoTransactionQuarantined",
                entity_type="PurchaseOrder",
                entity_id=row.purchase_order_id,
                operation="UPDATE",
                actor="ERPilotMigration",
                source="ManualMigration",
                source_reference=row.order_number,
                before={"status": previous_status},
                after={"status": row.status},
                metadata={"created_by": row.created_by},
            )
        db.commit()
        print("-" * 60)
        print("Legacy demo transactions were quarantined.")
        print(f"CorrelationID: {correlation_id}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Report or quarantine known ERPilot legacy demo "
            "transactions."
        )
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply ExcludedDemo status changes.",
    )
    args = parser.parse_args()
    quarantine_legacy_demo_data(apply_changes=args.apply)


if __name__ == "__main__":
    main()
