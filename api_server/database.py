"""
SQLAlchemy async database engine and ORM models.
"""
from datetime import datetime, timezone
from typing import AsyncGenerator

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    text,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from config import DATABASE_URL

_is_sqlite = DATABASE_URL.startswith("sqlite")
engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    **({} if _is_sqlite else {"pool_size": 10, "max_overflow": 5}),
)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class InspectionResult(Base):
    __tablename__ = "inspection_results"

    # BigInteger for PostgreSQL; Integer (rowid alias) for SQLite autoincrement
    id                 = Column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    device_id          = Column(String(64), nullable=False, index=True)
    camera_id          = Column(String(64), nullable=False)
    line_id            = Column(String(32), nullable=False, index=True)
    timestamp_captured = Column(DateTime(timezone=True))
    timestamp_inferred = Column(DateTime(timezone=True), nullable=False, index=True)
    result             = Column(String(4), nullable=False)
    defect_class       = Column(String(32), nullable=False)
    confidence         = Column(Numeric(6, 4), nullable=False)
    needs_review       = Column(Boolean, nullable=False, default=False)
    created_at         = Column(DateTime(timezone=True), nullable=False,
                                default=lambda: datetime.now(timezone.utc),
                                server_default=text("NOW()"))


class InspectionAlert(Base):
    __tablename__ = "inspection_alerts"

    # BigInteger for PostgreSQL; Integer (rowid alias) for SQLite autoincrement
    id                 = Column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    alert_type         = Column(String(64), nullable=False, default="NG_RATE_EXCEEDED")
    line_id            = Column(String(32), nullable=False, index=True)
    device_id          = Column(String(64), nullable=False)
    window_start       = Column(DateTime(timezone=True), nullable=False)
    window_end         = Column(DateTime(timezone=True), nullable=False)
    total_count        = Column(Integer, nullable=False)
    ng_count           = Column(Integer, nullable=False)
    ng_rate            = Column(Numeric(6, 4), nullable=False)
    ng_rate_threshold  = Column(Numeric(6, 4), nullable=False)
    defect_breakdown   = Column(JSON)
    created_at         = Column(DateTime(timezone=True), nullable=False,
                                default=lambda: datetime.now(timezone.utc),
                                server_default=text("NOW()"))


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
