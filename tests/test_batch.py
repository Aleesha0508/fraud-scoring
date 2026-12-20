
from sqlalchemy.exc import SQLAlchemyError

from app.models import Decision


API_HEADERS = {"X-API-Key": "test-client-api-key"}


def make_transaction(step, amount, name):
    return {
        "step": step,
        "type": "PAYMENT",
        "amount": amount,
        "nameOrig": name,
        "oldbalanceOrg": 50000,
        "nameDest": "M_BATCH_DEST",
        "oldbalanceDest": 10000,
    }


def test_batch_scoring_returns_results_in_original_order(client, db_session):
    transactions = [
        make_transaction(302, 300, "C_BATCH_ORIG"),
        make_transaction(300, 100, "C_BATCH_ORIG"),
        make_transaction(301, 200, "C_BATCH_ORIG"),
    ]

    response = client.post(
        "/api/score/batch",
        headers=API_HEADERS,
        json={"transactions": transactions},
    )

    assert response.status_code == 200
    result = response.json()

    assert len(result["results"]) == 3
    assert [item["index"] for item in result["results"]] == [0, 1, 2]

    assert all(
        item["transaction_id"] is not None
        for item in result["results"]
    )

    assert result["degraded_count"] == 0
    assert result["latency_ms"] >= 0

    for item in result["results"]:
        assert item["error"] is None
        assert 0 <= item["score"] <= 1
        assert item["decision"] in ["allow", "flag"]
        assert item["degraded"] is False

    records = db_session.query(Decision).all()
    assert len(records) == 3
    assert all(record.client_id is not None for record in records)


def test_batch_scoring_requires_at_least_one_transaction(client):
    response = client.post(
        "/api/score/batch",
        headers=API_HEADERS,
        json={"transactions": []},
    )

    assert response.status_code == 422


def test_batch_scoring_rejects_more_than_500_transactions(client):
    transaction = make_transaction(
        300,
        100,
        "C_BATCH_LIMIT",
    )

    response = client.post(
        "/api/score/batch",
        headers=API_HEADERS,
        json={"transactions": [transaction] * 501},
    )

    assert response.status_code == 422


def test_batch_continues_after_individual_scoring_failure(
    client,
    db_session,
    monkeypatch,
):
    from app.routers import score as score_router

    original_function = score_router.score_one_transaction
    call_count = 0

    def fail_second_transaction(
        transaction,
        request,
        client_record,
        model_version,
    ):
        nonlocal call_count
        call_count += 1

        if call_count == 2:
            raise RuntimeError("Internal test error")

        return original_function(
            transaction,
            request,
            client_record,
            model_version,
        )

    monkeypatch.setattr(
        score_router,
        "score_one_transaction",
        fail_second_transaction,
    )

    transactions = [
        make_transaction(300, 100, "C_PARTIAL_ORIG"),
        make_transaction(301, 200, "C_PARTIAL_ORIG"),
        make_transaction(302, 300, "C_PARTIAL_ORIG"),
    ]

    response = client.post(
        "/api/score/batch",
        headers=API_HEADERS,
        json={"transactions": transactions},
    )

    assert response.status_code == 200
    results = response.json()["results"]

    assert results[0]["error"] is None
    assert results[1]["error"] == "Scoring failed for this transaction."
    assert results[1]["score"] is None
    assert results[2]["error"] is None

    assert db_session.query(Decision).count() == 2


def test_batch_database_failure_returns_503(
    client,
    db_session,
    monkeypatch,
):
    rollback_called = False

    def fail_commit():
        raise SQLAlchemyError("Simulated database failure")

    def track_rollback():
        nonlocal rollback_called
        rollback_called = True

    monkeypatch.setattr(db_session, "commit", fail_commit)
    monkeypatch.setattr(db_session, "rollback", track_rollback)

    transaction = make_transaction(
        300,
        100,
        "C_BATCH_DB_FAILURE",
    )

    response = client.post(
        "/api/score/batch",
        headers=API_HEADERS,
        json={"transactions": [transaction]},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "Unable to persist batch scoring decisions."
    )
    assert rollback_called
