
from sqlalchemy.exc import SQLAlchemyError

from app.models import Client, Decision, ModelVersion


API_HEADERS = {"X-API-Key": "test-client-api-key"}


def payment_transaction():
    return {
        "step": 300,
        "type": "PAYMENT",
        "amount": 1000,
        "nameOrig": "C123456789",
        "oldbalanceOrg": 50000,
        "nameDest": "M987654321",
        "oldbalanceDest": 10000,
    }


def test_scoring_saves_decision_to_database(client, db_session):
    response = client.post(
        "/api/score",
        headers=API_HEADERS,
        json=payment_transaction(),
    )

    assert response.status_code == 200
    result = response.json()

    assert 0 <= result["score"] <= 1
    assert result["decision"] in ["allow", "flag"]
    assert result["model_version"] == "XGBoost Fraud Risk Scoring"
    assert result["degraded"] is False

    record = db_session.query(Decision).one()
    test_client = db_session.query(Client).filter_by(name="Test Client").one()
    model_version = (
        db_session.query(ModelVersion)
        .filter_by(active=True)
        .one()
    )

    assert record.client_id == test_client.id
    assert record.account_id == "C123456789"
    assert record.features["amount"] == 1000
    assert record.score == result["score"]
    assert record.decision == result["decision"]
    assert record.reasons == result["reasons"]
    assert record.model_version_id == model_version.id
    assert record.latency_ms >= 0
    assert record.degraded is False


def test_high_risk_transaction_is_flagged(client, db_session):
    transaction = {
        "step": 300,
        "type": "TRANSFER",
        "amount": 500000,
        "nameOrig": "C123456789",
        "oldbalanceOrg": 500000,
        "nameDest": "C987654321",
        "oldbalanceDest": 0,
    }

    response = client.post(
        "/api/score",
        headers=API_HEADERS,
        json=transaction,
    )

    assert response.status_code == 200
    result = response.json()

    assert result["decision"] == "flag"
    assert result["degraded"] is False
    assert result["score"] >= 0.94921416
    assert len(result["reasons"]) > 0

    record = db_session.query(Decision).one()

    assert record.decision == "flag"
    assert record.features["amount"] == 500000
    assert record.account_id == "C123456789"
    assert record.degraded is False


def test_database_failure_returns_503(client, db_session, monkeypatch):
    def fail_commit():
        raise SQLAlchemyError("Simulated database failure")

    rollback_called = False

    def track_rollback():
        nonlocal rollback_called
        rollback_called = True

    monkeypatch.setattr(db_session, "commit", fail_commit)
    monkeypatch.setattr(db_session, "rollback", track_rollback)

    response = client.post(
        "/api/score",
        headers=API_HEADERS,
        json=payment_transaction(),
    )

    assert response.status_code == 503
    assert response.json()["detail"] == (
        "Unable to persist scoring decision."
    )
    assert rollback_called
