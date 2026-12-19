
import random

import pytest

from app.velocity import VelocityTracker


def generate_transactions():
    rng = random.Random(42)
    transactions = []
    transaction_number = 0

    # 100 steps × 10 transactions = 1,000 transactions.
    for step in range(1, 101):
        current_step_transactions = []

        for _ in range(10):
            transaction_number += 1

            current_step_transactions.append({
                "transaction_id": f"parity-{transaction_number}",
                "step": step,
                "type": "TRANSFER",
                "amount": float(rng.randint(100, 100000)),
                "nameOrig": f"ORIG_{rng.randint(1, 30)}",
                "oldbalanceOrg": 100000.0,
                "nameDest": f"DEST_{rng.randint(1, 25)}",
                "oldbalanceDest": 50000.0,
            })

        # Shuffle transactions within each step.
        rng.shuffle(current_step_transactions)

        transactions.extend(current_step_transactions)

    return transactions


def test_redis_matches_in_memory_tracker_for_1000_transactions(client):
    redis_store = client.app.state.redis_velocity_store
    memory_tracker = VelocityTracker()

    transactions = generate_transactions()

    assert len(transactions) == 1000

    compared = 0

    for step in range(1, 101):
        step_transactions = [
            transaction
            for transaction in transactions
            if transaction["step"] == step
        ]

        for transaction in step_transactions:
            expected = memory_tracker.get_features(transaction)

            actual = redis_store.get_features(transaction)

            assert actual.degraded is False

            assert actual.features == pytest.approx(
                expected,
                rel=1e-9,
                abs=1e-9,
            ), (
                f"Velocity mismatch at step {step}, "
                f"transaction {transaction['transaction_id']}"
            )

            compared += 1

        # Commit the entire step to the reference tracker.
        memory_tracker.flush_current_step()

    assert compared == 1000

    print(
        f"\nRedis parity verified: "
        f"{compared} transactions across 100 steps."
    )
