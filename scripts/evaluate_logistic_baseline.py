
import json
from pathlib import Path

import numpy as np
import pyarrow.dataset as ds

from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    precision_recall_curve,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "processed"
METADATA_PATH = ROOT / "models" / "model_metadata.json"
OUTPUT_PATH = ROOT / "reports" / "logistic_baseline_comparison.json"

TRAIN_END = 301
VALIDATION_END = 355
TEST_END = 743
TARGET_PRECISION = 0.90

# Load the exact feature list used by XGBoost.
metadata = json.loads(METADATA_PATH.read_text())
features = metadata["features"]

dataset = ds.dataset(str(DATA_PATH), format="parquet")
columns = features + ["step", "isFraud"]


def load_period(start_step, end_step):
    print(f"Loading steps {start_step}–{end_step}...", flush=True)

    table = dataset.to_table(
        columns=columns,
        filter=(
            (ds.field("step") >= start_step)
            & (ds.field("step") <= end_step)
        ),
    )

    frame = table.to_pandas()

    X = frame[features].astype(np.float32)
    y = frame["isFraud"].astype(np.int8)

    print(
        f"  Rows: {len(frame):,} | "
        f"Fraud: {int(y.sum()):,} | "
        f"Prevalence: {y.mean():.4%}",
        flush=True,
    )

    return X, y


def main():
    # Chronological data split.
    X_train, y_train = load_period(1, TRAIN_END)
    X_val, y_val = load_period(TRAIN_END + 1, VALIDATION_END)
    X_test, y_test = load_period(VALIDATION_END + 1, TEST_END)

    # Original Logistic Regression baseline.
    print("\nTraining Logistic Regression baseline...", flush=True)

    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("model", LogisticRegression(
            class_weight="balanced",
            max_iter=1000,
            random_state=42,
        )),
    ])

    pipeline.fit(X_train, y_train)

    print("Training complete.", flush=True)

    # Select operating threshold using validation data only.
    print("\nSelecting threshold on validation set...", flush=True)

    val_probabilities = pipeline.predict_proba(X_val)[:, 1]

    precision, recall, thresholds = precision_recall_curve(
        y_val,
        val_probabilities,
    )

    valid_indices = np.where(
        precision[:-1] >= TARGET_PRECISION
    )[0]

    if len(valid_indices) > 0:
        best_index = int(
            valid_indices[np.argmax(recall[valid_indices])]
        )
        threshold_strategy = (
            "Highest validation recall at precision >= 90%"
        )
    else:
        # The baseline cannot meet the 90% precision target.
        # Use its best validation F1 threshold instead.
        f1_scores = (
            2 * precision[:-1] * recall[:-1]
            / (precision[:-1] + recall[:-1] + 1e-10)
        )

        best_index = int(np.argmax(f1_scores))
        threshold_strategy = (
            "Best validation F1 "
            "(90% precision target unattainable)"
        )

    threshold = float(thresholds[best_index])

    validation_precision = float(precision[best_index])
    validation_recall = float(recall[best_index])

    print(f"Threshold strategy: {threshold_strategy}")
    print(f"Selected threshold: {threshold:.10f}")
    print(f"Validation precision: {validation_precision:.4f}")
    print(f"Validation recall: {validation_recall:.4f}")

    # Evaluate once on the untouched test period.
    print("\nEvaluating on untouched test set...", flush=True)

    test_probabilities = pipeline.predict_proba(X_test)[:, 1]
    test_predictions = (
        test_probabilities >= threshold
    ).astype(np.int8)

    tn, fp, fn, tp = confusion_matrix(
        y_test,
        test_predictions,
        labels=[0, 1],
    ).ravel()

    results = {
        "model": "Logistic Regression baseline",
        "features": features,
        "split": {
            "train_steps": [1, TRAIN_END],
            "validation_steps": [TRAIN_END + 1, VALIDATION_END],
            "test_steps": [VALIDATION_END + 1, TEST_END],
            "train_rows": int(len(y_train)),
            "validation_rows": int(len(y_val)),
            "test_rows": int(len(y_test)),
            "train_fraud": int(y_train.sum()),
            "validation_fraud": int(y_val.sum()),
            "test_fraud": int(y_test.sum()),
        },
        "threshold_selection": threshold_strategy,
        "threshold": threshold,
        "validation": {
            "precision": validation_precision,
            "recall": validation_recall,
        },
        "test": {
            "pr_auc": float(
                average_precision_score(y_test, test_probabilities)
            ),
            "precision": float(
                precision_score(
                    y_test,
                    test_predictions,
                    zero_division=0,
                )
            ),
            "recall": float(
                recall_score(
                    y_test,
                    test_predictions,
                    zero_division=0,
                )
            ),
            "f1": float(
                f1_score(
                    y_test,
                    test_predictions,
                    zero_division=0,
                )
            ),
            "confusion_matrix": {
                "tn": int(tn),
                "fp": int(fp),
                "fn": int(fn),
                "tp": int(tp),
            },
            "flagged_transactions": int(test_predictions.sum()),
            "fraud_prevalence": float(y_test.mean()),
        },
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(results, indent=2))

    print("\n BASELINE TEST RESULTS ")
    print(json.dumps(results, indent=2))
    print(f"\nSaved results to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
