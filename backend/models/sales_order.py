from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class SalesOrder(Base):
    __tablename__ = "SalesOrders"

    sales_order_id: Mapped[int] = mapped_column(
        "SalesOrderID",
        primary_key=True,
        autoincrement=True,
    )

    order_number: Mapped[str] = mapped_column(
        "OrderNumber",
        String(50),
        unique=True,
        nullable=False,
    )

    customer_id: Mapped[int] = mapped_column(
        "CustomerID",
        ForeignKey("Customers.CustomerID"),
        nullable=False,
    )

    order_date: Mapped[datetime] = mapped_column(
        "OrderDate",
        DateTime,
        nullable=False,
        default=utc_now,
    )

    status: Mapped[str] = mapped_column(
        "Status",
        String(50),
        nullable=False,
        default="Pending",
    )

    total_amount: Mapped[Decimal] = mapped_column(
        "TotalAmount",
        Numeric(14, 2),
        nullable=False,
        default=0,
    )

    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DateTime,
        nullable=False,
        default=utc_now,
    )