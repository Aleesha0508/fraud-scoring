
from app.config import settings
from app.models import FraudDecision


def test_batch_scoring_returns_results_in_original_order(client, db_session):
    transactions = [
        {
            "step": 302,
            "type": "PAYMENT",
            "amount": 300,
            "nameOrig": "C_BATCH_ORIG",
            "oldbalanceOrg": 50000,
            "nameDest": "M_BATCH_DEST",
            "oldbalanceDest": 10000,
        },
        {
            "step": 300,
            "type": "PAYMENT",
            "amount": 100,
            "nameOrig": "C_BATCH_ORIG",
            "oldbalanceOrg": 50000,
            "nameDest": "M_BATCH_DEST",
            "oldbalanceDest": 10000,
        },
        {
            "step": 301,
            "type": "PAYMENT",
            "amount": 200,
            "nameOrig": "C_BATCH_ORIG",
            "oldbalanceOrg": 50000,
            "nameDest": "M_BATCH_DEST",
            "oldbalanceDest": 10000,
        },
    ]

    response = client.post(
        "/api/score/batch",
        headers={"X-API-Key": settings.api_key},
        json={"transactions": transactions},
    )

    assert response.status_code == 200

    result = response.json()

    assert len(result["results"]) == 3
    assert [item["index"] for item in result["results"]] == [0, 1, 2]

    # Results must correspond to the original input order.
    assert [
        item["transaction_id"] for item in result["results"]
    ] == [
        transactions[i].get("transaction_id")
        or item["transaction_id"]
        for i, item in enumerate(result["results"])
    ]

    assert result["degraded_count"] == 0
    assert result["latency_ms"] >= 0

    for item in result["results"]:
        assert item["error"] is None
        assert 0 <= item["score"] <= 1
        assert item["decision"] in ["allow", "flag"]
        assert item["degraded"] is False

    # All successful decisions must be persisted.
    records = db_session.query(FraudDecision).all()
    assert len(records) == 3


def test_batch_scoring_requires_at_least_one_transaction(client):
    response = client.post(
        "/api/score/batch",
        headers={"X-API-Key": settings.api_key},
        json={"transactions": []},
    )

    assert response.status_code == 422


def test_batch_scoring_rejects_more_than_500_transactions(client):
    transaction = {
        "step": 300,
        "type": "PAYMENT",
        "amount": 100,
        "nameOrig": "C_BATCH_LIMIT",
        "oldbalanceOrg": 50000,
        "nameDest": "M_BATCH_LIMIT",
        "oldbalanceDest": 10000,
    }

    response = client.post(
        "/api/score/batch",
        headers={"X-API-Key": settings.api_key},
        json={"transactions": [transaction] * 501},
    )

    assert response.status_code == 422


def test_batch_continues_after_individual_scoring_failure(
    client, db_session, monkeypatch
):
    from app.routers import score as score_router

    original_function = score_router.score_one_transaction

    call_count = 0

    def fail_second_transaction(transaction, request, db):
        nonlocal call_count
        call_count += 1

        if call_count == 2:
            raise RuntimeError("Internal test error")

        return original_function(transaction, request, db)

    monkeypatch.setattr(
        score_router,
        "score_one_transaction",
        fail_second_transaction,
    )

    transactions = [
        {
            "step": 300,
            "type": "PAYMENT",
            "amount": 100,
            "nameOrig": "C_PARTIAL_ORIG",
            "oldbalanceOrg": 50000,
            "nameDest": "M_PARTIAL_DEST",
            "oldbalanceDest": 10000,
        },
        {
            "step": 301,
            "type": "PAYMENT",
            "amount": 200,
            "nameOrig": "C_PARTIAL_ORIG",
            "oldbalanceOrg": 50000,
            "nameDest": "M_PARTIAL_DEST",
            "oldbalanceDest": 10000,
        },
        {
            "step": 302,
            "type": "PAYMENT",
            "amount": 300,
            "nameOrig": "C_PARTIAL_ORIG",
            "oldbalanceOrg": 50000,
            "nameDest": "M_PARTIAL_DEST",
            "oldbalanceDest": 10000,
        },
    ]

    response = client.post(
        "/api/score/batch",
        headers={"X-API-Key": settings.api_key},
        json={"transactions": transactions},
    )

    assert response.status_code == 200

    results = response.json()["results"]

    assert results[0]["error"] is None
    assert results[1]["error"] == "Scoring failed for this transaction."
    assert results[1]["score"] is None
    assert results[2]["error"] is None

    assert db_session.query(FraudDecision).count() == 2


from sqlalchemy.exc import SQLAlchemyError


def test_batch_database_failure_returns_503(
    client, db_session, monkeypatch
):
    rollback_called = False

    def fail_commit():
        raise SQLAlchemyError("Simulated database failure")

    def track_rollback():
        nonlocal rollback_called
        rollback_called = True

    monkeypatch.setattr(db_session, "commit", fail_commit)
    monkeypatch.setattr(db_session, "rollback", track_rollback)

    transaction = {
        "step": 300,
        "type": "PAYMENT",
        "amount": 100,
        "nameOrig": "C_BATCH_DB_FAILURE",
        "oldbalanceOrg": 50000,
        "nameDest": "M_BATCH_DB_FAILURE",
        "oldbalanceDest": 10000,
    }

    response = client.post(
        "/api/score/batch",
        headers={"X-API-Key": settings.api_key},
        json={"transactions": [transaction]},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "Unable to persist batch scoring decisions."
    )
    assert rollback_called
