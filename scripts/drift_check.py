
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Add the project root to Python's import path.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy.exc import SQLAlchemyError

from app.database import SessionLocal
from app.models import Decision
from src.drift import calculate_feature_psi


REFERENCE_PATH = PROJECT_ROOT / "models" / "drift_reference.json"
REPORT_PATH = PROJECT_ROOT / "reports" / "drift_report.md"

MINIMUM_SAMPLE_SIZE = 500


def load_reference() -> dict:
    if not REFERENCE_PATH.exists():
        raise FileNotFoundError(
            f"Drift reference not found: {REFERENCE_PATH}"
        )

    with REFERENCE_PATH.open() as file:
        return json.load(file)


def fetch_recent_decisions(window_hours: int) -> list:
    cutoff = datetime.now(timezone.utc) - timedelta(
        hours=window_hours
    )

    with SessionLocal() as db:
        return (
            db.query(
                Decision.features,
                Decision.score,
                Decision.created_at,
            )
            .filter(Decision.created_at >= cutoff)
            .order_by(Decision.created_at.desc())
            .all()
        )


def build_report(
    decisions: list,
    reference: dict,
    window_hours: int,
) -> tuple[str, int]:
    now = datetime.now(timezone.utc)

    report_lines = [
        "# Fraud Scoring — Data Drift Report",
        "",
        f"- Generated: {now.isoformat()}",
        f"- Observation window: last {window_hours} hours",
        f"- Decisions found: {len(decisions):,}",
        f"- Minimum required decisions: {MINIMUM_SAMPLE_SIZE:,}",
        f"- Model threshold: `{reference['threshold']}`",
        f"- Reference training split: steps "
        f"`1–{reference['training_max_step']}`",
        "",
    ]

    if len(decisions) < MINIMUM_SAMPLE_SIZE:
        report_lines.extend(
            [
                "## Result",
                "",
                "**INSUFFICIENT DATA**",
                "",
                f"Only {len(decisions):,} decisions were found. "
                f"At least {MINIMUM_SAMPLE_SIZE:,} are required "
                "before PSI can be interpreted.",
                "",
                "No drift conclusion has been made.",
            ]
        )

        return "\n".join(report_lines), 2

    current_values = {}

    for feature_name in reference["monitored_features"]:
        if feature_name == "score":
            values = [
                row.score
                for row in decisions
                if row.score is not None
            ]
        else:
            values = [
                row.features.get(feature_name)
                for row in decisions
                if isinstance(row.features, dict)
                and row.features.get(feature_name) is not None
            ]

        current_values[feature_name] = values

    results = []
    insufficient_features = []

    for feature_name, values in current_values.items():
        try:
            result = calculate_feature_psi(
                reference["features"][feature_name],
                values,
            )

            if result["sample_count"] < MINIMUM_SAMPLE_SIZE:
                insufficient_features.append(
                    (feature_name, result["sample_count"])
                )
                continue

            results.append(
                {
                    "feature": feature_name,
                    "psi": result["psi"],
                    "status": result["status"],
                    "sample_count": result["sample_count"],
                }
            )

        except (ValueError, KeyError) as error:
            insufficient_features.append(
                (feature_name, str(error))
            )

    results.sort(
        key=lambda item: item["psi"],
        reverse=True,
    )

    if insufficient_features:
        report_lines.extend(
            [
                "## Features with insufficient or invalid data",
                "",
            ]
        )

        for feature_name, detail in insufficient_features:
            report_lines.append(
                f"- `{feature_name}`: {detail}"
            )

        report_lines.append("")

    if not results:
        report_lines.extend(
            [
                "## Result",
                "",
                "**INSUFFICIENT DATA**",
                "",
                "No monitored feature had enough valid observations.",
            ]
        )

        return "\n".join(report_lines), 2

    report_lines.extend(
        [
            "## PSI results",
            "",
            "| Feature | PSI | Status | Valid samples |",
            "|---|---:|---|---:|",
        ]
    )

    for result in results:
        report_lines.append(
            f"| `{result['feature']}` "
            f"| {result['psi']:.6f} "
            f"| {result['status'].upper()} "
            f"| {result['sample_count']:,} |"
        )

    drifted = [
        result
        for result in results
        if result["status"] == "drift"
    ]

    watch = [
        result
        for result in results
        if result["status"] == "watch"
    ]

    report_lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- **Stable:** PSI below 0.10.",
            "- **Watch:** PSI from 0.10 to below 0.25.",
            "- **Drift:** PSI of 0.25 or higher.",
            "",
            f"- Stable features: "
            f"{sum(r['status'] == 'stable' for r in results)}",
            f"- Features to watch: {len(watch)}",
            f"- Drifted features: {len(drifted)}",
            "",
        ]
    )

    if drifted:
        report_lines.extend(
            [
                "## Result",
                "",
                "**DRIFT DETECTED**",
                "",
                "One or more monitored distributions exceeded "
                "the PSI drift threshold. Investigate the affected "
                "features before relying on model performance.",
            ]
        )
        exit_code = 1

    elif watch:
        report_lines.extend(
            [
                "## Result",
                "",
                "**MONITOR**",
                "",
                "Some features have entered the watch range. "
                "Continue monitoring and investigate persistent changes.",
            ]
        )
        exit_code = 0

    else:
        report_lines.extend(
            [
                "## Result",
                "",
                "**STABLE**",
                "",
                "No monitored feature exceeded the watch threshold.",
            ]
        )
        exit_code = 0

    report_lines.extend(
        [
            "",
            "## Important limitation",
            "",
            "The reference distribution was built from PaySim "
            "synthetic training data. A stable PSI result does not "
            "prove that a real-world fraud population is stable, "
            "nor does it guarantee model accuracy. PSI measures "
            "distribution changes, not prediction correctness.",
            "",
        ]
    )

    return "\n".join(report_lines), exit_code


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Calculate PSI for recent fraud decisions."
    )

    parser.add_argument(
        "--hours",
        type=int,
        default=24,
        help="Number of recent hours to inspect (default: 24).",
    )

    args = parser.parse_args()

    if not 1 <= args.hours <= 720:
        parser.error("--hours must be between 1 and 720.")

    print("=" * 65)
    print("FRAUD SCORING DRIFT CHECK")
    print("=" * 65)

    try:
        reference = load_reference()

        print(f"Observation window: {args.hours} hours")
        print("Connecting to PostgreSQL...")

        decisions = fetch_recent_decisions(args.hours)

        print(f"Decisions found: {len(decisions):,}")

        report, exit_code = build_report(
            decisions,
            reference,
            args.hours,
        )

        REPORT_PATH.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        REPORT_PATH.write_text(report)

        print(f"\nReport saved: {REPORT_PATH}")

        if exit_code == 2:
            print("\nINSUFFICIENT DATA")
        elif exit_code == 1:
            print("\nDRIFT DETECTED")
        else:
            print("\nDrift check completed.")

        sys.exit(exit_code)

    except (FileNotFoundError, SQLAlchemyError) as error:
        print(f"\nERROR: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
