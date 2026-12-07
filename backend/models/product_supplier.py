from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class ProductSupplier(Base):
    """Approved supplier offers for a product."""

    __tablename__ = "ProductSuppliers"
    __table_args__ = (
        UniqueConstraint(
            "ProductID",
            "SupplierID",
            name="UQ_ProductSuppliers_Product_Supplier",
        ),
    )

    product_supplier_id: Mapped[int] = mapped_column(
        "ProductSupplierID",
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    product_id: Mapped[int] = mapped_column(
        "ProductID",
        ForeignKey("Products.ProductID"),
        nullable=False,
        index=True,
    )

    supplier_id: Mapped[int] = mapped_column(
        "SupplierID",
        ForeignKey("Suppliers.SupplierID"),
        nullable=False,
        index=True,
    )

    unit_cost: Mapped[Decimal] = mapped_column(
        "UnitCost",
        Numeric(12, 2),
        nullable=False,
    )

    lead_time_days: Mapped[int | None] = mapped_column(
        "LeadTimeDays",
        Integer,
        nullable=True,
    )

    minimum_order_quantity: Mapped[int] = mapped_column(
        "MinimumOrderQuantity",
        Integer,
        nullable=False,
        default=1,
    )

    is_approved: Mapped[bool] = mapped_column(
        "IsApproved",
        Boolean,
        nullable=False,
        default=True,
    )

    is_preferred: Mapped[bool] = mapped_column(
        "IsPreferred",
        Boolean,
        nullable=False,
        default=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DateTime,
        nullable=False,
        default=utc_now,
    )
