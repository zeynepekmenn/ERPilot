from datetime import datetime

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class Customer(Base):
    __tablename__ = "Customers"

    customer_id: Mapped[int] = mapped_column(
        "CustomerID",
        primary_key=True,
        autoincrement=True,
    )

    customer_name: Mapped[str] = mapped_column(
        "CustomerName",
        String(150),
        nullable=False,
    )

    customer_type: Mapped[str] = mapped_column(
        "CustomerType",
        String(50),
        nullable=False,
        default="Individual",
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

    city: Mapped[str | None] = mapped_column(
        "City",
        String(100),
        nullable=True,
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