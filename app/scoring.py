
from uuid import uuid4

import pandas as pd
import xgboost as xgb

from app.redis_velocity import RedisVelocityStore
from src.features import (
    assemble_model_features,
    build_pre_transaction_features,
)


def build_scoring_features(
    transaction: dict,
    expected_features: list[str],
    velocity_store,
):
    transaction = transaction.copy()

    transaction["transaction_id"] = (
        transaction.get("transaction_id") or str(uuid4())
    )

    df = pd.DataFrame([transaction])
    static_features = build_pre_transaction_features(df)

    velocity_result = velocity_store.get_features(transaction)

    if isinstance(velocity_result, dict):
        velocity_features_dict = velocity_result
        degraded = False
        legacy_tracker = True
    else:
        velocity_features_dict = velocity_result.features
        degraded = velocity_result.degraded
        legacy_tracker = False

    velocity_features = pd.DataFrame(
        [velocity_features_dict],
        index=df.index,
    )

    X = assemble_model_features(
        static_features,
        velocity_features,
        expected_features,
    )

    if legacy_tracker:
        return X

    return X, degraded


def predict_fraud(model: xgb.Booster, X: pd.DataFrame) -> float:
    dmatrix = xgb.DMatrix(X)
    probability = model.predict(dmatrix)
    return float(probability[0])
