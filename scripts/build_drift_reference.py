
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data" / "processed"
MODEL_DIR = PROJECT_ROOT / "models"

MODEL_PATH = MODEL_DIR / "fraud_xgboost.json"
METADATA_PATH = MODEL_DIR / "model_metadata.json"
OUTPUT_PATH = MODEL_DIR / "drift_reference.json"

TRAINING_MAX_STEP = 301
MAX_SAMPLE_ROWS = 250_000
RANDOM_SEED = 42

# Representative features for monitoring.
MONITORED_FEATURES = [
    "amount",
    "oldbalanceOrg",
    "oldbalanceDest",
    "amount_to_balance_ratio",
    "type_TRANSFER",
    "dest_txn_count_1",
    "dest_amount_sum_1",
    "orig_txn_count_1",
    "orig_amount_sum_1",
    "orig_txn_count_24",
]

SCORE_COLUMN = "score"
BIN_COUNT = 10


def load_metadata() -> dict:
    if not METADATA_PATH.exists():
        raise FileNotFoundError(
            f"Model metadata not found: {METADATA_PATH}"
        )

    with METADATA_PATH.open() as file:
        return json.load(file)


def load_model() -> xgb.Booster:
    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Model file not found: {MODEL_PATH}"
        )

    model = xgb.Booster()
    model.load_model(str(MODEL_PATH))
    return model


def calculate_reference_bins(
    values: np.ndarray,
    bin_count: int = BIN_COUNT,
) -> dict:
    values = np.asarray(values, dtype=np.float64)

    if values.size == 0:
        raise ValueError("Cannot build bins from an empty array.")

    if not np.isfinite(values).all():
        raise ValueError("Reference values contain NaN or infinity.")

    # Calculate internal quantile boundaries.
    quantiles = np.linspace(0, 1, bin_count + 1)[1:-1]

    raw_edges = np.quantile(values, quantiles)

    # Repeated values can collapse quantile boundaries.
    # Deduplication supports constant and low-cardinality features.
    edges = np.unique(raw_edges)

    # Outer bins are open-ended:
    # (-inf, edge_1], ..., (edge_n, +inf)
    bin_indices = np.searchsorted(
        edges,
        values,
        side="right",
    )

    counts = np.bincount(
        bin_indices,
        minlength=len(edges) + 1,
    )

    proportions = counts / len(values)

    return {
        "edges": [float(value) for value in edges],
        "reference_proportions": [
            float(value) for value in proportions
        ],
        "reference_min": float(values.min()),
        "reference_max": float(values.max()),
        "reference_mean": float(values.mean()),
        "reference_sample_count": int(len(values)),
        "actual_bin_count": int(len(proportions)),
    }


def main() -> None:
    print("=" * 65)
    print("BUILDING FRAUD MODEL DRIFT REFERENCE")
    print("=" * 65)

    metadata = load_metadata()
    model = load_model()

    model_features = metadata["features"]

    missing_features = (
        set(MONITORED_FEATURES) - set(model_features)
    )

    if missing_features:
        raise ValueError(
            f"Monitored features are not in model metadata: "
            f"{sorted(missing_features)}"
        )

    parquet_files = sorted(DATA_DIR.glob("features_*.parquet"))

    if not parquet_files:
        raise FileNotFoundError(
            f"No processed Parquet files found in {DATA_DIR}"
        )

    print(f"Model: {metadata['model_name']}")
    print(f"Model features: {len(model_features)}")
    print(f"Monitoring features: {len(MONITORED_FEATURES)}")
    print(f"Parquet files: {len(parquet_files)}")
    print(f"Training split: step <= {TRAINING_MAX_STEP}")
    print(f"Maximum reference sample: {MAX_SAMPLE_ROWS:,}")

    rng = np.random.default_rng(RANDOM_SEED)

    sampled_values = np.empty(
        (0, len(MONITORED_FEATURES) + 1),
        dtype=np.float32,
    )
    sampled_priorities = np.empty(0, dtype=np.float64)

    total_training_rows = 0

    columns_to_read = sorted(
        set(model_features + ["step"])
    )

    for file_index, parquet_path in enumerate(
        parquet_files,
        start=1,
    ):
        df = pd.read_parquet(
            parquet_path,
            columns=columns_to_read,
        )

        training_df = df.loc[
            df["step"] <= TRAINING_MAX_STEP
        ]

        if training_df.empty:
            continue

        X = training_df[model_features].astype(
            np.float32
        )

        if not np.isfinite(X.to_numpy()).all():
            raise ValueError(
                f"Non-finite model features in {parquet_path.name}"
            )

        # Use the exact saved model. No retraining occurs.
        predictions = model.predict(
            xgb.DMatrix(
                X,
                feature_names=model_features,
            )
        )

        batch_values = np.column_stack(
            [
                training_df[MONITORED_FEATURES].to_numpy(
                    dtype=np.float32
                ),
                predictions.astype(np.float32),
            ]
        )

        total_training_rows += len(training_df)

        # Uniform reservoir-style sampling using random priorities.
        batch_priorities = rng.random(len(batch_values))

        combined_values = np.concatenate(
            [sampled_values, batch_values],
            axis=0,
        )

        combined_priorities = np.concatenate(
            [sampled_priorities, batch_priorities],
            axis=0,
        )

        if len(combined_values) > MAX_SAMPLE_ROWS:
            selected_indices = np.argpartition(
                combined_priorities,
                -MAX_SAMPLE_ROWS,
            )[-MAX_SAMPLE_ROWS:]

            sampled_values = combined_values[selected_indices]
            sampled_priorities = combined_priorities[
                selected_indices
            ]
        else:
            sampled_values = combined_values
            sampled_priorities = combined_priorities

        print(
            f"[{file_index}/{len(parquet_files)}] "
            f"{parquet_path.name}: "
            f"{len(training_df):,} training rows"
        )

        del df, training_df, X, predictions
        del batch_values, combined_values, combined_priorities

    if total_training_rows == 0:
        raise RuntimeError(
            "No training rows found. Check the Parquet files "
            "and training step boundary."
        )

    if len(sampled_values) < 1_000:
        raise RuntimeError(
            "Too few rows available to build a useful reference."
        )

    print("\nTraining data processing complete.")
    print(f"Total training rows: {total_training_rows:,}")
    print(f"Reference sample rows: {len(sampled_values):,}")

    all_monitored_names = MONITORED_FEATURES + [SCORE_COLUMN]

    feature_references = {}

    for column_index, feature_name in enumerate(
        all_monitored_names
    ):
        values = sampled_values[:, column_index]

        feature_references[feature_name] = (
            calculate_reference_bins(values)
        )

        reference = feature_references[feature_name]

        print(
            f"{feature_name:28} "
            f"bins={reference['actual_bin_count']:2} "
            f"mean={reference['reference_mean']:.6f}"
        )

    output = {
        "reference_version": 1,
        "model_name": metadata["model_name"],
        "model_features": model_features,
        "monitored_features": all_monitored_names,
        "training_max_step": TRAINING_MAX_STEP,
        "training_rows": total_training_rows,
        "sample_rows": len(sampled_values),
        "max_sample_rows": MAX_SAMPLE_ROWS,
        "bin_count_requested": BIN_COUNT,
        "threshold": metadata["threshold"],
        "created_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "features": feature_references,
    }

    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    with OUTPUT_PATH.open("w") as file:
        json.dump(
            output,
            file,
            indent=4,
        )

    print("\n" + "=" * 65)
    print("DRIFT REFERENCE CREATED")
    print("=" * 65)
    print(f"Output: {OUTPUT_PATH}")
    print(f"Training rows: {total_training_rows:,}")
    print(f"Sample rows: {len(sampled_values):,}")
    print(f"Monitored distributions: {len(feature_references)}")
    print(f"Model threshold: {metadata['threshold']}")
    print("Model retrained: NO")


if __name__ == "__main__":
    main()
