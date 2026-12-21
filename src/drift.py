
from __future__ import annotations

from typing import Any

import numpy as np


DEFAULT_EPSILON = 1e-4

STABLE_THRESHOLD = 0.10
DRIFT_THRESHOLD = 0.25


def calculate_psi(
    reference_proportions: list[float] | np.ndarray,
    current_proportions: list[float] | np.ndarray,
    eps: float = DEFAULT_EPSILON,
) -> float:
    """
    Calculate Population Stability Index (PSI).

    Both distributions must use the same bin boundaries.
    Zero proportions are clipped to avoid log(0).
    """
    expected = np.asarray(
        reference_proportions,
        dtype=np.float64,
    )

    actual = np.asarray(
        current_proportions,
        dtype=np.float64,
    )

    if expected.ndim != 1 or actual.ndim != 1:
        raise ValueError("PSI distributions must be one-dimensional.")

    if len(expected) == 0 or len(actual) == 0:
        raise ValueError("PSI distributions cannot be empty.")

    if len(expected) != len(actual):
        raise ValueError(
            "Reference and current distributions must have "
            "the same number of bins."
        )

    if not np.isfinite(expected).all():
        raise ValueError("Reference proportions contain non-finite values.")

    if not np.isfinite(actual).all():
        raise ValueError("Current proportions contain non-finite values.")

    if (expected < 0).any() or (actual < 0).any():
        raise ValueError("Distribution proportions cannot be negative.")

    if not np.isclose(expected.sum(), 1.0, atol=1e-6):
        raise ValueError("Reference proportions must sum to 1.")

    if not np.isclose(actual.sum(), 1.0, atol=1e-6):
        raise ValueError("Current proportions must sum to 1.")

    if eps <= 0:
        raise ValueError("Epsilon must be greater than zero.")

    expected = np.clip(expected, eps, None)
    actual = np.clip(actual, eps, None)

    # Renormalize after clipping so each distribution sums to 1.
    expected = expected / expected.sum()
    actual = actual / actual.sum()

    psi_components = (
        (actual - expected)
        * np.log(actual / expected)
    )

    return float(np.sum(psi_components))


def calculate_bin_proportions(
    values: list[float] | np.ndarray,
    edges: list[float] | np.ndarray,
) -> list[float]:
    """
    Place current observations into the reference bins.

    The outer bins are open-ended:
    (-inf, edge_1], ..., (edge_n, +inf)
    """
    values_array = np.asarray(
        values,
        dtype=np.float64,
    )

    edges_array = np.asarray(
        edges,
        dtype=np.float64,
    )

    if values_array.ndim != 1:
        raise ValueError("Feature values must be one-dimensional.")

    if edges_array.ndim != 1:
        raise ValueError("Bin edges must be one-dimensional.")

    if not np.isfinite(edges_array).all():
        raise ValueError("Bin edges contain non-finite values.")

    if len(edges_array) > 1 and not np.all(
        np.diff(edges_array) > 0
    ):
        raise ValueError("Bin edges must be strictly increasing.")

    # Ignore missing or non-finite observations.
    values_array = values_array[
        np.isfinite(values_array)
    ]

    if len(values_array) == 0:
        raise ValueError(
            "Cannot calculate proportions from an empty feature."
        )

    bin_indices = np.searchsorted(
        edges_array,
        values_array,
        side="right",
    )

    bin_counts = np.bincount(
        bin_indices,
        minlength=len(edges_array) + 1,
    )

    proportions = bin_counts / len(values_array)

    return [
        float(value)
        for value in proportions
    ]


def calculate_feature_psi(
    reference: dict[str, Any],
    current_values: list[float] | np.ndarray,
    eps: float = DEFAULT_EPSILON,
) -> dict[str, Any]:
    """
    Calculate PSI for one feature using its saved reference bins.
    """
    if "edges" not in reference:
        raise KeyError("Reference is missing 'edges'.")

    if "reference_proportions" not in reference:
        raise KeyError(
            "Reference is missing 'reference_proportions'."
        )

    reference_proportions = reference[
        "reference_proportions"
    ]

    current_proportions = calculate_bin_proportions(
        current_values,
        reference["edges"],
    )

    psi_value = calculate_psi(
        reference_proportions,
        current_proportions,
        eps=eps,
    )

    return {
        "psi": psi_value,
        "status": classify_psi(psi_value),
        "reference_proportions": reference_proportions,
        "current_proportions": current_proportions,
        "sample_count": int(
            np.isfinite(
                np.asarray(current_values, dtype=np.float64)
            ).sum()
        ),
    }


def classify_psi(psi_value: float) -> str:
    """Classify a PSI value using the project's thresholds."""
    if not np.isfinite(psi_value):
        raise ValueError("PSI value must be finite.")

    if psi_value < STABLE_THRESHOLD:
        return "stable"

    if psi_value < DRIFT_THRESHOLD:
        return "watch"

    return "drift"
