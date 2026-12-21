
import math

import pytest

from src.drift import (
    calculate_bin_proportions,
    calculate_feature_psi,
    calculate_psi,
    classify_psi,
)


def test_identical_distributions_produce_zero_psi():
    proportions = [0.2, 0.3, 0.5]

    result = calculate_psi(proportions, proportions)

    assert result == pytest.approx(0.0, abs=1e-10)


def test_psi_matches_hand_calculated_value():
    expected = [0.6, 0.4]
    actual = [0.5, 0.5]

    expected_psi = sum(
        (a - e) * math.log(a / e)
        for e, a in zip(expected, actual)
    )

    result = calculate_psi(expected, actual)

    assert result == pytest.approx(expected_psi)


def test_empty_bins_produce_finite_psi():
    result = calculate_psi(
        [0.5, 0.5],
        [1.0, 0.0],
    )

    assert math.isfinite(result)
    assert result > 0


def test_bin_proportions_use_reference_boundaries():
    values = [0, 5, 10, 15, 20]
    edges = [10, 20]

    result = calculate_bin_proportions(values, edges)

    assert result == pytest.approx([0.4, 0.4, 0.2])


def test_non_finite_values_are_ignored():
    values = [1.0, float("nan"), 2.0, float("inf")]
    edges = [1.5]

    result = calculate_bin_proportions(values, edges)

    assert result == pytest.approx([0.5, 0.5])


def test_feature_psi_returns_expected_structure():
    reference = {
        "edges": [10.0, 20.0],
        "reference_proportions": [0.4, 0.4, 0.2],
    }

    result = calculate_feature_psi(
        reference,
        [5.0, 15.0, 25.0],
    )

    assert result["psi"] >= 0
    assert result["status"] in {"stable", "watch", "drift"}
    assert result["sample_count"] == 3
    assert len(result["current_proportions"]) == 3


@pytest.mark.parametrize(
    ("psi_value", "expected_status"),
    [
        (0.05, "stable"),
        (0.10, "watch"),
        (0.20, "watch"),
        (0.25, "drift"),
        (0.50, "drift"),
    ],
)
def test_psi_classification(psi_value, expected_status):
    assert classify_psi(psi_value) == expected_status


def test_invalid_distribution_sum_raises_error():
    with pytest.raises(ValueError, match="sum to 1"):
        calculate_psi(
            [0.5, 0.5],
            [0.2, 0.2],
        )


def test_negative_proportions_raise_error():
    with pytest.raises(ValueError, match="negative"):
        calculate_psi(
            [0.5, 0.5],
            [-0.1, 1.1],
        )


def test_mismatched_bin_counts_raise_error():
    with pytest.raises(ValueError, match="same number of bins"):
        calculate_psi(
            [0.5, 0.5],
            [1.0],
        )
