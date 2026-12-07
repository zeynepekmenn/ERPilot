from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base


class OrderItem(Base):
    __tablename__ = "OrderItems"

    order_item_id: Mapped[int] = mapped_column(
        "OrderItemID",
        primary_key=True,
        autoincrement=True,
    )

    sales_order_id: Mapped[int] = mapped_column(
        "SalesOrderID",
        ForeignKey("SalesOrders.SalesOrderID"),
        nullable=False,
    )

    product_id: Mapped[int] = mapped_column(
        "ProductID",
        ForeignKey("Products.ProductID"),
        nullable=False,
    )

    quantity: Mapped[int] = mapped_column(
        "Quantity",
        nullable=False,
    )

    unit_price: Mapped[Decimal] = mapped_column(
        "UnitPrice",
        Numeric(12, 2),
        nullable=False,
    )

    line_total: Mapped[Decimal] = mapped_column(
        "LineTotal",
        Numeric(14, 2),
        nullable=False,
    )