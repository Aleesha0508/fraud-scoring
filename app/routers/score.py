
import time
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_db
from app.models import FraudDecision
from app.schemas import (
    TransactionRequest,
    TransactionResponse,
    BatchTransactionRequest,
    BatchTransactionResponse,
    BatchTransactionResult,
)
from app.scoring import build_scoring_features, predict_fraud
from src.explain import explain_prediction
from app.auth import verify_api_key


router = APIRouter()


def score_one_transaction(transaction, request, db):
    start_time = time.perf_counter()

    model = request.app.state.model
    metadata = request.app.state.metadata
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

    record = FraudDecision(
        transaction_type=transaction.type,
        amount=transaction.amount,
        fraud_score=score,
        decision=decision,
        model_version=metadata["model_name"],
        latency_ms=latency_ms,
        degraded=degraded,
    )

    return (
        TransactionResponse(
            score=score,
            decision=decision,
            reasons=reasons,
            model_version=metadata["model_name"],
            latency_ms=latency_ms,
            degraded=degraded,
        ),
        record,
    )


@router.post(
    "/api/score",
    response_model=TransactionResponse,
)
def score_transaction(
    transaction: TransactionRequest,
    request: Request,
    db: Session = Depends(get_db),
    api_key: str = Depends(verify_api_key),
):
    try:
        result, record = score_one_transaction(
            transaction,
            request,
            db,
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
    api_key: str = Depends(verify_api_key),
):
    batch_start = time.perf_counter()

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
                db,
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
