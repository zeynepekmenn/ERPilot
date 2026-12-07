from datetime import datetime

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class Warehouse(Base):
    __tablename__ = "Warehouses"

    warehouse_id: Mapped[int] = mapped_column(
        "WarehouseID",
        primary_key=True,
        autoincrement=True,
    )

    warehouse_name: Mapped[str] = mapped_column(
        "WarehouseName",
        String(150),
        nullable=False,
    )

    city: Mapped[str] = mapped_column(
        "City",
        String(100),
        nullable=False,
    )

    country: Mapped[str] = mapped_column(
        "Country",
        String(100),
        nullable=False,
        default="Türkiye",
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