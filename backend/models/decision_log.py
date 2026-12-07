from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class DecisionLog(Base):
    __tablename__ = "DecisionLogs"

    decision_log_id: Mapped[int] = mapped_column(
        "DecisionLogID",
        primary_key=True,
        autoincrement=True,
    )

    product_id: Mapped[int] = mapped_column(
        "ProductID",
        ForeignKey("Products.ProductID"),
        nullable=False,
    )

    scenario_name: Mapped[str] = mapped_column(
        "ScenarioName",
        String(100),
        nullable=False,
    )

    decision: Mapped[str] = mapped_column(
        "Decision",
        String(150),
        nullable=False,
    )

    reason: Mapped[str] = mapped_column(
        "Reason",
        Text,
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        "Status",
        String(50),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        "CreatedAt",
        DateTime,
        nullable=False,
        default=utc_now,
    )