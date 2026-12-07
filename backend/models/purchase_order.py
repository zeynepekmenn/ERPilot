from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class PurchaseOrder(Base):
    __tablename__ = "PurchaseOrders"

    purchase_order_id: Mapped[int] = mapped_column(
        "PurchaseOrderID",
        primary_key=True,
        autoincrement=True,
    )

    order_number: Mapped[str] = mapped_column(
        "OrderNumber",
        String(50),
        unique=True,
        nullable=False,
    )

    product_id: Mapped[int] = mapped_column(
        "ProductID",
        ForeignKey("Products.ProductID"),
        nullable=False,
    )

    supplier_id: Mapped[int] = mapped_column(
        "SupplierID",
        ForeignKey("Suppliers.SupplierID"),
        nullable=False,
    )

    quantity: Mapped[int] = mapped_column(
        "Quantity",
        nullable=False,
    )

    unit_cost: Mapped[Decimal] = mapped_column(
        "UnitCost",
        Numeric(12, 2),
        nullable=False,
    )

    total_amount: Mapped[Decimal] = mapped_column(
        "TotalAmount",
        Numeric(14, 2),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        "Status",
        String(50),
        nullable=False,
        default="PendingApproval",
    )

    order_date: Mapped[datetime] = mapped_column(
        "OrderDate",
        DateTime,
        nullable=False,
        default=utc_now,
    )

    expected_delivery_date: Mapped[datetime | None] = mapped_column(
        "ExpectedDeliveryDate",
        DateTime,
        nullable=True,
    )

    created_by: Mapped[str] = mapped_column(
        "CreatedBy",
        String(50),
        nullable=False,
        default="ERPilot",
    )