from decimal import Decimal

from sqlalchemy.orm import Session

from backend.config import settings
from backend.database.database import engine
from backend.models.price_proposal import PriceProposal
from backend.models.product import Product
from backend.models.purchase_order import PurchaseOrder
from backend.models.supplier import Supplier

ANALYZABLE_PROPOSAL_STATUSES = (
    "Received",
    "AnomalyDetected",
)
ACTIONABLE_PO_STATUSES = (
    "PendingApproval",
    "Approved",
    "Ordered",
    "Shipped",
    "PartiallyDelivered",
    "Delayed",
)


def check_price_anomaly(
    proposal_ids: list[int] | None = None,
) -> list[dict]:
    """Detect anomalies from actual supplier price proposals stored in SQL."""

    session = Session(engine)
    anomaly_cases: list[dict] = []
    try:
        query = (
            session.query(
                PriceProposal,
                PurchaseOrder,
                Product,
                Supplier,
            )
            .join(
                PurchaseOrder,
                PurchaseOrder.purchase_order_id
                == PriceProposal.purchase_order_id,
            )
            .join(
                Product,
                Product.product_id == PurchaseOrder.product_id,
            )
            .join(
                Supplier,
                Supplier.supplier_id == PriceProposal.supplier_id,
            )
            .filter(
                PriceProposal.status.in_(
                    ANALYZABLE_PROPOSAL_STATUSES
                ),
                PurchaseOrder.status.in_(ACTIONABLE_PO_STATUSES),
                PriceProposal.increase_percentage
                >= Decimal(
                    str(settings.price_anomaly_threshold_percent)
                ),
            )
        )
        if proposal_ids:
            query = query.filter(
                PriceProposal.price_proposal_id.in_(proposal_ids)
            )
        rows = query.order_by(
            PriceProposal.created_at.asc(),
            PriceProposal.price_proposal_id.asc(),
        ).all()

        print("=" * 60)
        print("PRICE ANOMALY RULE RESULTS")
        print("=" * 60)
        if not rows:
            print("No price anomaly detected.")
            return anomaly_cases

        for proposal, purchase_order, product, supplier in rows:
            case = {
                "rule_type": "PriceAnomaly",
                "severity": "Critical",
                "price_proposal_id": proposal.price_proposal_id,
                "purchase_order_id": (
                    purchase_order.purchase_order_id
                ),
                "order_number": purchase_order.order_number,
                "product_id": product.product_id,
                "product_name": product.product_name,
                "supplier_id": supplier.supplier_id,
                "supplier_name": supplier.supplier_name,
                "quantity": purchase_order.quantity,
                "status": purchase_order.status,
                "latest_order_date": purchase_order.order_date,
                "historical_average": float(
                    proposal.old_unit_cost
                ),
                "latest_unit_cost": float(
                    proposal.proposed_unit_cost
                ),
                "increase_rate": float(
                    proposal.increase_percentage / Decimal(100)
                ),
                "increase_percentage": float(
                    proposal.increase_percentage
                ),
                "currency": proposal.currency,
                "effective_date": proposal.effective_date,
                "proposal_source": proposal.source,
                "source_reference": (
                    proposal.source_reference
                    or f"PriceProposal:{proposal.price_proposal_id}"
                ),
                "reason": (
                    f"The supplier proposed "
                    f"{proposal.proposed_unit_cost:.2f} "
                    f"{proposal.currency} for {product.product_name}; "
                    f"the stored ERP unit cost is "
                    f"{proposal.old_unit_cost:.2f}. The increase is "
                    f"{proposal.increase_percentage:.2f}%."
                ),
            }
            anomaly_cases.append(case)
            print(
                f"Price Proposal ID: {proposal.price_proposal_id}"
            )
            print(
                f"Purchase Order ID: "
                f"{purchase_order.purchase_order_id}"
            )
            print(f"Order Number: {purchase_order.order_number}")
            print(f"Product: {product.product_name}")
            print(f"Supplier: {supplier.supplier_name}")
            print(
                "Stored ERP Unit Cost: "
                f"{proposal.old_unit_cost:.2f}"
            )
            print(
                "Proposed Unit Cost: "
                f"{proposal.proposed_unit_cost:.2f}"
            )
            print(
                "Price Increase: "
                f"{proposal.increase_percentage:.2f}%"
            )
            print("Rule Status: CRITICAL")
            print("-" * 60)

        return anomaly_cases
    except Exception as exc:
        print(f"Price anomaly rule error: {exc}")
        raise
    finally:
        session.close()


if __name__ == "__main__":
    cases = check_price_anomaly()
    print(f"\nReturned anomaly cases: {len(cases)}")
