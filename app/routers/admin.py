
from datetime import datetime, timedelta, timezone
import json
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import Decision, ModelVersion
from src.drift import calculate_feature_psi


router = APIRouter()

MIN_PSI_SAMPLE_SIZE = 500

REFERENCE_PATH = (
    Path(__file__).resolve().parents[2]
    / "models"
    / "drift_reference.json"
)


def verify_admin_key(
    x_admin_key: str | None = Header(default=None),
) -> None:
    configured_key = settings.admin_api_key

    if (
        not configured_key
        or not x_admin_key
        or not secrets.compare_digest(
            x_admin_key,
            configured_key,
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing admin API key",
        )


def load_drift_reference() -> dict:
    if not REFERENCE_PATH.exists():
        return {}

    with REFERENCE_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def calculate_window_psi(
    db: Session,
    cutoff: datetime,
) -> dict:
    rows = (
        db.query(Decision.features, Decision.score)
        .filter(Decision.created_at >= cutoff)
        .all()
    )

    sample_count = len(rows)

    if sample_count < MIN_PSI_SAMPLE_SIZE:
        return {
            "status": "insufficient_data",
            "n": sample_count,
            "minimum_required": MIN_PSI_SAMPLE_SIZE,
            "features": {},
        }

    reference = load_drift_reference()

    if not reference or "features" not in reference:
        return {
            "status": "reference_unavailable",
            "n": sample_count,
            "features": {},
        }

    feature_results = {}

    for feature_name, feature_reference in reference["features"].items():
        if feature_name == "score":
            values = [
                float(row.score)
                for row in rows
                if row.score is not None
            ]
        else:
            values = [
                float(row.features[feature_name])
                for row in rows
                if (
                    row.features
                    and feature_name in row.features
                    and row.features[feature_name] is not None
                )
            ]

        if len(values) < MIN_PSI_SAMPLE_SIZE:
            feature_results[feature_name] = {
                "status": "insufficient_data",
                "n": len(values),
            }
            continue

        try:
            result = calculate_feature_psi(
                feature_reference,
                values,
            )

            feature_results[feature_name] = {
                "psi": result["psi"],
                "status": result["status"],
                "n": result["sample_count"],
            }

        except (ValueError, KeyError, TypeError):
            feature_results[feature_name] = {
                "status": "calculation_error",
                "n": len(values),
            }

    statuses = [
        result["status"]
        for result in feature_results.values()
    ]

    if "drift" in statuses:
        overall_status = "drift"
    elif "watch" in statuses:
        overall_status = "watch"
    elif statuses and all(s == "stable" for s in statuses):
        overall_status = "stable"
    else:
        overall_status = "insufficient_data"

    return {
        "status": overall_status,
        "n": sample_count,
        "features": feature_results,
    }


@router.get(
    "/api/admin/stats",
    dependencies=[Depends(verify_admin_key)],
)
def get_admin_stats(
    window_hours: int = Query(default=24, ge=1, le=720),
    db: Session = Depends(get_db),
):
    cutoff = datetime.now(timezone.utc) - timedelta(
        hours=window_hours
    )

    flagged_expression = case(
        (Decision.decision == "flag", 1),
        else_=0,
    )

    degraded_expression = case(
        (Decision.degraded.is_(True), 1),
        else_=0,
    )

    aggregate = (
        db.query(
            func.count(Decision.id).label("total"),
            func.coalesce(
                func.sum(flagged_expression), 0
            ).label("flagged"),
            func.coalesce(
                func.sum(degraded_expression), 0
            ).label("degraded"),
            func.percentile_cont(0.50)
            .within_group(Decision.latency_ms)
            .label("p50_latency_ms"),
            func.percentile_cont(0.95)
            .within_group(Decision.latency_ms)
            .label("p95_latency_ms"),
            func.max(Decision.latency_ms).label("max_latency_ms"),
        )
        .filter(Decision.created_at >= cutoff)
        .one()
    )

    total = int(aggregate.total or 0)
    flagged = int(aggregate.flagged or 0)
    degraded = int(aggregate.degraded or 0)

    # Statistics grouped by model version.
    model_rows = (
        db.query(
            ModelVersion.name,
            func.count(Decision.id).label("total"),
            func.coalesce(
                func.sum(flagged_expression), 0
            ).label("flagged"),
            func.percentile_cont(0.95)
            .within_group(Decision.latency_ms)
            .label("p95_latency_ms"),
        )
        .join(
            ModelVersion,
            Decision.model_version_id == ModelVersion.id,
        )
        .filter(Decision.created_at >= cutoff)
        .group_by(ModelVersion.name)
        .all()
    )

    by_model_version = {}

    for row in model_rows:
        model_total = int(row.total or 0)
        model_flagged = int(row.flagged or 0)

        by_model_version[row.name] = {
            "total_decisions": model_total,
            "flagged_decisions": model_flagged,
            "fraud_rate": (
                model_flagged / model_total
                if model_total else 0.0
            ),
            "p95_latency_ms": (
                float(row.p95_latency_ms)
                if row.p95_latency_ms is not None
                else None
            ),
        }

    # Decisions grouped by hour.
    hourly_rows = (
        db.query(
            func.date_trunc(
                "hour", Decision.created_at
            ).label("hour"),
            func.count(Decision.id).label("count"),
        )
        .filter(Decision.created_at >= cutoff)
        .group_by("hour")
        .order_by("hour")
        .all()
    )

    decisions_per_hour = [
        {
            "hour": row.hour.isoformat(),
            "count": int(row.count),
        }
        for row in hourly_rows
    ]

    psi = calculate_window_psi(db, cutoff)

    return {
        "window_hours": window_hours,
        "total_decisions": total,
        "flagged_decisions": flagged,
        "fraud_rate": flagged / total if total else 0.0,
        "degraded_decisions": degraded,
        "degraded_rate": degraded / total if total else 0.0,
        "latency_ms": {
            "p50": (
                float(aggregate.p50_latency_ms)
                if aggregate.p50_latency_ms is not None
                else None
            ),
            "p95": (
                float(aggregate.p95_latency_ms)
                if aggregate.p95_latency_ms is not None
                else None
            ),
            "max": (
                float(aggregate.max_latency_ms)
                if aggregate.max_latency_ms is not None
                else None
            ),
        },
        "by_model_version": by_model_version,
        "decisions_per_hour": decisions_per_hour,
        "psi": psi,
    }
