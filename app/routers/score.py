
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import verify_api_key
from app.database import get_db
from app.models import Client, Decision, ModelVersion
from app.schemas import (
    TransactionRequest,
    TransactionResponse,
    BatchTransactionRequest,
    BatchTransactionResponse,
    BatchTransactionResult,
)
from app.scoring import build_scoring_features, predict_fraud
from src.explain import explain_prediction


router = APIRouter()


def get_active_model_version(db: Session) -> ModelVersion:
    model_version = (
        db.query(ModelVersion)
        .filter(ModelVersion.active.is_(True))
        .first()
    )

    if model_version is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No active model version is configured.",
        )

    return model_version


def score_one_transaction(
    transaction: TransactionRequest,
    request: Request,
    client: Client,
    model_version: ModelVersion,
):
    start_time = time.perf_counter()

    model = request.app.state.model
    threshold = request.app.state.threshold
    expected_features = request.app.state.features

    X, degraded = build_scoring_features(
        transaction.model_dump(),
        expected_features,
        request.app.state.redis_velocity_store,
    )

    score = predict_fraud(model, X)
    decision = "flag" if score >= threshold else "allow"

    if decision == "flag":
        reasons = explain_prediction(
            request.app.state.explainer,
            X,
            top_n=3,
        )
    else:
        reasons = []

    latency_ms = (time.perf_counter() - start_time) * 1000

    # Store the exact numerical features supplied to the model.
    model_features = {
        feature: float(value)
        for feature, value in X.iloc[0].items()
    }

    record = Decision(
        client_id=client.id,
        account_id=transaction.nameOrig,
        features=model_features,
        score=score,
        decision=decision,
        reasons=reasons,
        model_version_id=model_version.id,
        latency_ms=latency_ms,
        degraded=degraded,
    )

    result = TransactionResponse(
        score=score,
        decision=decision,
        reasons=reasons,
        model_version=model_version.name,
        latency_ms=latency_ms,
        degraded=degraded,
    )

    return result, record


@router.post(
    "/api/score",
    response_model=TransactionResponse,
)
def score_transaction(
    transaction: TransactionRequest,
    request: Request,
    db: Session = Depends(get_db),
    client: Client = Depends(verify_api_key),
):
    try:
        model_version = get_active_model_version(db)

        result, record = score_one_transaction(
            transaction,
            request,
            client,
            model_version,
        )

        db.add(record)
        db.commit()

        return result

    except SQLAlchemyError:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to persist scoring decision.",
        )


@router.post(
    "/api/score/batch",
    response_model=BatchTransactionResponse,
)
def score_batch(
    batch: BatchTransactionRequest,
    request: Request,
    db: Session = Depends(get_db),
    client: Client = Depends(verify_api_key),
):
    batch_start = time.perf_counter()

    try:
        model_version = get_active_model_version(db)
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to retrieve active model version.",
        )

    transactions = batch.transactions

    # Generate IDs before sorting so every transaction is identifiable.
    normalized_transactions = []

    for index, transaction in enumerate(transactions):
        if transaction.transaction_id is None:
            transaction = transaction.model_copy(
                update={"transaction_id": str(uuid4())}
            )

        normalized_transactions.append((index, transaction))

    # Process chronologically, preserving input order for equal steps.
    ordered_transactions = sorted(
        normalized_transactions,
        key=lambda item: (item[1].step, item[0]),
    )

    results = [None] * len(transactions)
    records = []

    for original_index, transaction in ordered_transactions:
        try:
            result, record = score_one_transaction(
                transaction,
                request,
                client,
                model_version,
            )

            results[original_index] = BatchTransactionResult(
                index=original_index,
                transaction_id=transaction.transaction_id,
                score=result.score,
                decision=result.decision,
                reasons=result.reasons,
                model_version=result.model_version,
                latency_ms=result.latency_ms,
                degraded=result.degraded,
            )

            records.append(record)

        except Exception:
            results[original_index] = BatchTransactionResult(
                index=original_index,
                transaction_id=transaction.transaction_id,
                latency_ms=0.0,
                error="Scoring failed for this transaction.",
            )

    # Persist all successful decisions in one transaction.
    if records:
        try:
            db.add_all(records)
            db.commit()

        except SQLAlchemyError:
            db.rollback()

            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Unable to persist batch scoring decisions.",
            )

    degraded_count = sum(
        1 for result in results
        if result is not None and result.degraded
    )

    total_latency_ms = (
        time.perf_counter() - batch_start
    ) * 1000

    return BatchTransactionResponse(
        results=results,
        degraded_count=degraded_count,
        latency_ms=total_latency_ms,
    )
