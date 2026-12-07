from datetime import UTC, datetime

from sqlalchemy.orm import DeclarativeBase


def utc_now() -> datetime:
    """SQL Server DateTime alanları için timezone içermeyen UTC zamanı döndürür."""

    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass