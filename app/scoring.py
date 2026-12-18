import pandas as pd
import xgboost as xgb

from app.velocity import VelocityTracker
from src.features import (
    build_pre_transaction_features,
    assemble_model_features,
)


def build_scoring_features(
    transaction: dict,
    expected_features: list[str],
    velocity_tracker: VelocityTracker,
) -> pd.DataFrame:

    df = pd.DataFrame([transaction])

    # Generate static pre-transaction features.
    static_features = build_pre_transaction_features(df)

    # Generate historical account activity features.
    velocity_data = velocity_tracker.get_features(transaction)

    velocity_features = pd.DataFrame(
        [velocity_data],
        index=df.index,
    )

    # Combine and enforce the exact feature order expected by XGBoost.
    X = assemble_model_features(
        static_features,
        velocity_features,
        expected_features,
    )

    return X


def predict_fraud(model: xgb.Booster, X: pd.DataFrame) -> float:
    dmatrix = xgb.DMatrix(X)
    probability = model.predict(dmatrix)

    return float(probability[0])