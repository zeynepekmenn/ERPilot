from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.models.base import Base, utc_now


class RuleRun(Base):
    """One persisted execution of the complete rules pipeline."""

    __tablename__ = "RuleRuns"

    rule_run_id: Mapped[int] = mapped_column(
        "RuleRunID",
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    correlation_id: Mapped[str] = mapped_column(
        "CorrelationID",
        String(64),
        nullable=False,
        unique=True,
        index=True,
    )
    trigger_source: Mapped[str] = mapped_column(
        "TriggerSource",
        String(80),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        "Status",
        String(50),
        nullable=False,
        default="Running",
    )
    demand_spike_count: Mapped[int] = mapped_column(
        "DemandSpikeCount",
        Integer,
        nullable=False,
        default=0,
    )
    supplier_delay_count: Mapped[int] = mapped_column(
        "SupplierDelayCount",
        Integer,
        nullable=False,
        default=0,
    )
    price_anomaly_count: Mapped[int] = mapped_column(
        "PriceAnomalyCount",
        Integer,
        nullable=False,
        default=0,
    )
    action_count: Mapped[int] = mapped_column(
        "ActionCount",
        Integer,
        nullable=False,
        default=0,
    )
    error_message: Mapped[str | None] = mapped_column(
        "ErrorMessage",
        Text,
        nullable=True,
    )
    started_at: Mapped[datetime] = mapped_column(
        "StartedAt",
        DateTime,
        nullable=False,
        default=utc_now,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        "CompletedAt",
        DateTime,
        nullable=True,
    )
