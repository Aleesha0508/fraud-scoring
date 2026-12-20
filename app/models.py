
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base


def utc_now():
    return datetime.now(timezone.utc)


# --------------------------------------------------
# LEGACY MODEL
# Temporarily retained while the migration is prepared.
# --------------------------------------------------



# --------------------------------------------------
# CLIENTS
# --------------------------------------------------

class Client(Base):
    __tablename__ = "clients"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False, unique=True, index=True)
    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


# --------------------------------------------------
# API KEYS
# --------------------------------------------------

class APIKey(Base):
    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, index=True)
    client_id = Column(
        Integer,
        ForeignKey("clients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    key_hash = Column(String(64), nullable=False, unique=True, index=True)
    active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


# --------------------------------------------------
# MODEL VERSIONS
# --------------------------------------------------

class ModelVersion(Base):
    __tablename__ = "model_versions"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False, unique=True, index=True)
    metrics = Column(JSONB, nullable=False, default=dict)
    threshold = Column(Float, nullable=True)
    active = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


# --------------------------------------------------
# DECISIONS
# --------------------------------------------------

class Decision(Base):
    __tablename__ = "decisions"

    id = Column(Integer, primary_key=True, index=True)

    client_id = Column(
        Integer,
        ForeignKey("clients.id"),
        nullable=False,
    )

    # Nullable to accommodate historical records that
    # did not store an account identifier.
    account_id = Column(String(100), nullable=True)

    features = Column(JSONB, nullable=False, default=dict)
    score = Column(Float, nullable=False)
    decision = Column(String(10), nullable=False)
    reasons = Column(JSONB, nullable=False, default=list)

    model_version_id = Column(
        Integer,
        ForeignKey("model_versions.id"),
        nullable=False,
    )

    latency_ms = Column(Float, nullable=False)
    degraded = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
    )
    created_at = Column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    __table_args__ = (
        Index(
            "ix_decisions_client_created_at",
            "client_id",
            "created_at",
        ),
    )
