
import time

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_db
from app.models import FraudDecision
from app.schemas import TransactionRequest, TransactionResponse
from app.scoring import build_scoring_features, predict_fraud
from src.explain import explain_prediction
from app.auth import verify_api_key


router = APIRouter()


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
    start_time = time.perf_counter()

    # Retrieve artifacts loaded during application startup.
    model = request.app.state.model
    metadata = request.app.state.metadata
    threshold = request.app.state.threshold
    expected_features = request.app.state.features

    # Convert the validated request into model features.
    X = build_scoring_features(
    transaction.model_dump(),
    expected_features,
    request.app.state.velocity_tracker,
  )

    # Generate fraud probability.
    score = predict_fraud(model, X)

    # Apply the configured threshold.
    decision = "flag" if score >= threshold else "allow"

    # Generate explanations only for flagged transactions.
    if decision == "flag":
        reasons = explain_prediction(
            request.app.state.explainer,
            X,
            top_n=3,
        )
    else:
        reasons = []

    latency_ms = (time.perf_counter() - start_time) * 1000

    # Save every scoring decision to PostgreSQL.
    db_record = FraudDecision(
        transaction_type=transaction.type,
        amount=transaction.amount,
        fraud_score=score,
        decision=decision,
        model_version=metadata["model_name"],
        latency_ms=latency_ms,
    )

    try:
      db.add(db_record)
      db.commit()
    except SQLAlchemyError:
      db.rollback()

      raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Unable to persist scoring decision.",
    )

    return TransactionResponse(
        score=score,
        decision=decision,
        reasons=reasons,
        model_version=metadata["model_name"],
        latency_ms=latency_ms,
    )
