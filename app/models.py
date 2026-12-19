
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String

from app.database import Base


class FraudDecision(Base):
    __tablename__ = "fraud_decisions"

    id = Column(Integer, primary_key=True, index=True)
    transaction_type = Column(String(20), nullable=False)
    amount = Column(Float, nullable=False)
    fraud_score = Column(Float, nullable=False)
    decision = Column(String(10), nullable=False)
    model_version = Column(String(100), nullable=False)
    latency_ms = Column(Float, nullable=False)
    degraded = Column(Boolean, nullable=False, default=False, server_default="false")
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
