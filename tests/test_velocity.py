
import pytest

from app.velocity import VelocityTracker
from app.scoring import build_scoring_features
from src.features import VELOCITY_FEATURES


def make_transaction(step, amount, origin, destination):
    return {
        "step": step,
        "type": "TRANSFER",
        "amount": amount,
        "nameOrig": origin,
        "oldbalanceOrg": 10000,
        "nameDest": destination,
        "oldbalanceDest": 5000,
    }


def test_first_transaction_has_zero_velocity():
    tracker = VelocityTracker()

    transaction = make_transaction(
        1, 100, "A", "B"
    )

    features = tracker.get_features(transaction)

    assert all(value == 0 for value in features.values())


def test_same_step_transactions_do_not_see_each_other():
    tracker = VelocityTracker()

    first = make_transaction(1, 100, "A", "B")
    second = make_transaction(1, 200, "A", "C")

    first_features = tracker.get_features(first)
    second_features = tracker.get_features(second)

    assert first_features["orig_txn_count_1"] == 0
    assert second_features["orig_txn_count_1"] == 0

    tracker.flush_current_step()

    third = make_transaction(2, 300, "A", "D")
    third_features = tracker.get_features(third)

    assert third_features["orig_txn_count_1"] == 2
    assert third_features["orig_amount_sum_1"] == 300


def test_velocity_window_expires_old_transactions():
    tracker = VelocityTracker()

    first = make_transaction(1, 100, "A", "B")

    tracker.get_features(first)
    tracker.flush_current_step()

    # Step 2: the transaction at step 1 is within window 1.
    second = make_transaction(2, 200, "C", "D")
    tracker.get_features(second)

    # Step 3: step 1 is outside the [2, 3) window.
    tracker.flush_current_step()

    third = make_transaction(3, 300, "A", "E")
    features = tracker.get_features(third)

    assert features["orig_txn_count_1"] == 0
    assert features["orig_amount_sum_1"] == 0

    # But step 1 remains inside the 6-step window.
    assert features["orig_txn_count_6"] == 1
    assert features["orig_amount_sum_6"] == 100


def test_out_of_order_steps_are_rejected():
    tracker = VelocityTracker()

    tracker.get_features(
        make_transaction(5, 100, "A", "B")
    )

    with pytest.raises(ValueError):
        tracker.get_features(
            make_transaction(4, 200, "A", "C")
        )
def test_scoring_features_use_velocity_history():
    tracker = VelocityTracker()

    expected_features = [
        "amount",
        "oldbalanceOrg",
        "oldbalanceDest",
        "log_amount",
        "amount_to_balance_ratio",
        "type_CASH_IN",
        "type_CASH_OUT",
        "type_DEBIT",
        "type_PAYMENT",
        "type_TRANSFER",
        *VELOCITY_FEATURES,
    ]

    first = make_transaction(1, 100, "A", "B")
    second = make_transaction(2, 200, "A", "C")

    # First transaction has no historical activity.
    build_scoring_features(first, expected_features, tracker)

    # Step 2 automatically commits step 1 to account history.
    second_features = build_scoring_features(
        second,
        expected_features,
        tracker,
    )

    assert second_features.loc[0, "orig_txn_count_1"] == 1
    assert second_features.loc[0, "orig_amount_sum_1"] == 100