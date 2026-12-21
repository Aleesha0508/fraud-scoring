from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

# Add the project root to Python's import path.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.drift import calculate_feature_psi, calculate_psi


REFERENCE_PATH = PROJECT_ROOT / "models" / "drift_reference.json"
REPORT_PATH = PROJECT_ROOT / "reports" / "drift_validation.md"


def load_reference() -> dict:
    with REFERENCE_PATH.open() as file:
        return json.load(file)


def make_stable_sample(
    edges: list[float],
    samples_per_bin: int = 1_000,
) -> np.ndarray:
    """Create values with exactly equal representation in every bin."""
    representatives = [edges[0] - 1.0]

    for lower, upper in zip(edges[:-1], edges[1:]):
        representatives.append((lower + upper) / 2.0)

    representatives.append(edges[-1] + 1.0)

    return np.repeat(
        np.asarray(representatives, dtype=np.float64),
        samples_per_bin,
    )


def make_shifted_sample(
    edges: list[float],
    sample_count: int = 10_000,
) -> np.ndarray:
    """Concentrate all observations above the reference range."""
    return np.full(
        sample_count,
        edges[-1] * 5.0,
        dtype=np.float64,
    )


def main() -> None:
    reference = load_reference()
    amount_reference = reference["features"]["amount"]

    edges = amount_reference["edges"]

    results = []

    # Test 1: Stable distribution.
    stable_values = make_stable_sample(edges)

    stable_result = calculate_feature_psi(
        amount_reference,
        stable_values,
    )

    assert stable_result["psi"] < 0.001, (
        f"Expected stable PSI near zero, got {stable_result['psi']}"
    )

    results.append(
        {
            "name": "Stable distribution",
            "psi": stable_result["psi"],
            "status": stable_result["status"],
            "samples": stable_result["sample_count"],
            "passed": True,
            "details": "Synthetic observations reproduce the reference bin proportions.",
        }
    )

    # Test 2: Deliberately shifted distribution.
    shifted_values = make_shifted_sample(edges)

    shifted_result = calculate_feature_psi(
        amount_reference,
        shifted_values,
    )

    assert shifted_result["psi"] > 0.25, (
        f"Expected drift PSI above 0.25, got {shifted_result['psi']}"
    )

    assert shifted_result["status"] == "drift"

    results.append(
        {
            "name": "Deliberately shifted distribution",
            "psi": shifted_result["psi"],
            "status": shifted_result["status"],
            "samples": shifted_result["sample_count"],
            "passed": True,
            "details": "All synthetic observations are placed above the reference amount range.",
        }
    )

    # Test 3: Hand-calculated PSI.
    expected = np.array([0.6, 0.4])
    actual = np.array([0.5, 0.5])

    manual_psi = float(
        np.sum(
            (actual - expected)
            * np.log(actual / expected)
        )
    )

    function_psi = calculate_psi(
        expected,
        actual,
    )

    assert math.isclose(
        function_psi,
        manual_psi,
        rel_tol=1e-10,
        abs_tol=1e-12,
    )

    results.append(
        {
            "name": "Hand-calculated PSI",
            "psi": function_psi,
            "status": "calculation verified",
            "samples": 2,
            "passed": True,
            "details": "Function output matches the mathematical PSI formula.",
        }
    )

    # Test 4: Empty bins.
    empty_bin_psi = calculate_psi(
        [0.5, 0.5],
        [1.0, 0.0],
    )

    assert math.isfinite(empty_bin_psi)

    results.append(
        {
            "name": "Empty-bin handling",
            "psi": empty_bin_psi,
            "status": "finite",
            "samples": 1,
            "passed": True,
            "details": "Zero-frequency bins are safely handled using epsilon clipping.",
        }
    )

    # Build a Markdown report.
    lines = [
        "# Fraud Scoring — Synthetic Drift Validation",
        "",
        f"- Generated: {datetime.now(timezone.utc).isoformat()}",
        "- Feature tested: `amount`",
        "- Reference: Day 2 training split (steps 1–301)",
        "- Model retrained: **No**",
        f"- Model threshold: `{reference['threshold']}`",
        "",
        "## Test results",
        "",
        "| Test | PSI | Status | Samples | Result |",
        "|---|---:|---|---:|---|",
    ]

    for result in results:
        lines.append(
            f"| {result['name']} "
            f"| {result['psi']:.8f} "
            f"| {result['status']} "
            f"| {result['samples']:,} "
            f"| {'PASS' if result['passed'] else 'FAIL'} |"
        )

    lines.extend(
        [
            "",
            "## Details",
            "",
        ]
    )

    for result in results:
        lines.extend(
            [
                f"### {result['name']}",
                "",
                result["details"],
                "",
            ]
        )

    lines.extend(
        [
            "## Interpretation",
            "",
            "- PSI below 0.10: stable.",
            "- PSI from 0.10 to below 0.25: watch.",
            "- PSI of 0.25 or higher: drift.",
            "",
            "The shifted sample is deliberately synthetic. It validates "
            "the PSI detection mechanism; it does not demonstrate drift "
            "in real production traffic.",
            "",
            "The live drift checker still requires at least 500 valid "
            "recent decisions before interpreting PSI.",
            "",
        ]
    )

    REPORT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    REPORT_PATH.write_text("\n".join(lines))

    print("=" * 65)
    print("SYNTHETIC DRIFT VALIDATION")
    print("=" * 65)

    for result in results:
        print(
            f"{result['name']}: "
            f"PSI={result['psi']:.8f} "
            f"Status={result['status']} PASS"
        )

    print(f"\nReport saved: {REPORT_PATH}")
    print("\nALL FOUR TESTS PASSED")


if __name__ == "__main__":
    main()
