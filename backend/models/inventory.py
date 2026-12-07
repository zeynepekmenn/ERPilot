from datetime import datetime

from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class Inventory(Base):
    __tablename__ = "Inventory"

    inventory_id: Mapped[int] = mapped_column(
        "InventoryID",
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

    quantity_on_hand: Mapped[int] = mapped_column(
        "QuantityOnHand",
        nullable=False,
        default=0,
    )

    reserved_quantity: Mapped[int] = mapped_column(
        "ReservedQuantity",
        nullable=False,
        default=0,
    )

    last_updated: Mapped[datetime] = mapped_column(
        "LastUpdated",
        DateTime,
        nullable=False,
        default=utc_now,
    )