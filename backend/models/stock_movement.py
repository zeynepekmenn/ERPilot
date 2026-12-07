from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class StockMovement(Base):
    __tablename__ = "StockMovements"

    stock_movement_id: Mapped[int] = mapped_column(
        "StockMovementID",
        primary_key=True,
        autoincrement=True,
    )

    product_id: Mapped[int] = mapped_column(
        "ProductID",
        ForeignKey("Products.ProductID"),
        nullable=False,
    )

    warehouse_id: Mapped[int] = mapped_column(
        "WarehouseID",
        ForeignKey("Warehouses.WarehouseID"),
        nullable=False,
    )

    movement_type: Mapped[str] = mapped_column(
        "MovementType",
        String(50),
        nullable=False,
    )

    quantity: Mapped[int] = mapped_column(
        "Quantity",
        nullable=False,
    )

    reference_type: Mapped[str | None] = mapped_column(
        "ReferenceType",
        String(50),
        nullable=True,
    )

    reference_id: Mapped[int | None] = mapped_column(
        "ReferenceID",
        nullable=True,
    )

    movement_date: Mapped[datetime] = mapped_column(
        "MovementDate",
        DateTime,
        nullable=False,
        default=utc_now,
    )

    notes: Mapped[str | None] = mapped_column(
        "Notes",
        String(500),
        nullable=True,
    )