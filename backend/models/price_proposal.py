from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class PriceProposal(Base):
    """Supplier-proposed price kept separate from the approved PO price."""

    __tablename__ = "PriceProposals"

    price_proposal_id: Mapped[int] = mapped_column(
        "PriceProposalID",
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    proposal_key: Mapped[str] = mapped_column(
        "ProposalKey",
        String(180),
        nullable=False,
        unique=True,
        index=True,
    )
    purchase_order_id: Mapped[int] = mapped_column(
        "PurchaseOrderID",
        ForeignKey("PurchaseOrders.PurchaseOrderID"),
        nullable=False,
        index=True,
    )
    supplier_id: Mapped[int] = mapped_column(
        "SupplierID",
        ForeignKey("Suppliers.SupplierID"),
        nullable=False,
    )
    old_unit_cost: Mapped[Decimal] = mapped_column(
        "OldUnitCost",
        Numeric(12, 2),
        nullable=False,
    )
    proposed_unit_cost: Mapped[Decimal] = mapped_column(
        "ProposedUnitCost",
        Numeric(12, 2),
        nullable=False,
    )
    increase_percentage: Mapped[Decimal] = mapped_column(
        "IncreasePercentage",
        Numeric(12, 4),
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(
        "Currency",
        String(10),
        nullable=False,
        default="TRY",
    )
    effective_date: Mapped[datetime | None] = mapped_column(
        "EffectiveDate",
        DateTime,
        nullable=True,
    )
    source: Mapped[str] = mapped_column(
        "Source",
        String(80),
        nullable=False,
    )
    source_reference: Mapped[str | None] = mapped_column(
        "SourceReference",
        String(200),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(
        "Status",
        String(50),
        nullable=False,
        default="Received",
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DateTime,
        nullable=False,
        default=utc_now,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        "ResolvedAt",
        DateTime,
        nullable=True,
    )
