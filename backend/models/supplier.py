from datetime import datetime

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class Supplier(Base):
    __tablename__ = "Suppliers"

    supplier_id: Mapped[int] = mapped_column(
        "SupplierID",
        primary_key=True,
        autoincrement=True,
    )

    supplier_name: Mapped[str] = mapped_column(
        "SupplierName",
        String(150),
        nullable=False,
    )

    contact_name: Mapped[str | None] = mapped_column(
        "ContactName",
        String(120),
        nullable=True,
    )

    email: Mapped[str | None] = mapped_column(
        "Email",
        String(150),
        nullable=True,
    )

    phone: Mapped[str | None] = mapped_column(
        "Phone",
        String(30),
        nullable=True,
    )

    lead_time_days: Mapped[int] = mapped_column(
        "LeadTimeDays",
        nullable=False,
        default=7,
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