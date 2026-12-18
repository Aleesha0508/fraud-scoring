import json
from pathlib import Path

import shap
import xgboost as xgb


PROJECT_ROOT = Path(__file__).resolve().parent.parent

MODEL_PATH = PROJECT_ROOT / "models" / "fraud_xgboost.json"
METADATA_PATH = PROJECT_ROOT / "models" / "model_metadata.json"


def load_model_artifacts():

    # Load XGBoost model
    model = xgb.Booster()
    model.load_model(str(MODEL_PATH))

    # Load model metadata
    with open(METADATA_PATH, "r") as f:
        metadata = json.load(f)

    # Validate feature count
    expected_features = metadata["features"]

    if model.num_features() != len(expected_features):
        raise ValueError(
            "Model feature count does not match metadata."
        )

    # Initialize SHAP explainer once
    explainer = shap.TreeExplainer(model)

    return {
        "model": model,
        "metadata": metadata,
        "explainer": explainer,
        "threshold": metadata["threshold"],
        "features": expected_features,
    }