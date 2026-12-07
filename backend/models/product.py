from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class Product(Base):
    __tablename__ = "Products"

    product_id: Mapped[int] = mapped_column(
        "ProductID",
        primary_key=True,
        autoincrement=True,
    )

    supplier_id: Mapped[int] = mapped_column(
        "SupplierID",
        ForeignKey("Suppliers.SupplierID"),
        nullable=False,
    )

    sku: Mapped[str] = mapped_column(
        "SKU",
        String(50),
        unique=True,
        nullable=False,
    )

    product_name: Mapped[str] = mapped_column(
        "ProductName",
        String(150),
        nullable=False,
    )

    category: Mapped[str] = mapped_column(
        "Category",
        String(100),
        nullable=False,
    )

    unit_price: Mapped[Decimal] = mapped_column(
        "UnitPrice",
        Numeric(12, 2),
        nullable=False,
    )

    reorder_level: Mapped[int] = mapped_column(
        "ReorderLevel",
        nullable=False,
        default=10,
    )

    is_active: Mapped[bool] = mapped_column(
        "IsActive",
        Boolean,
        nullable=False,
        default=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DateTime,
        nullable=False,
        default=utc_now,
    )