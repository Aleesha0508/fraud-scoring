
from app.models import APIKey, Decision


def transaction_payload():
    return {
        "step": 300,
        "type": "PAYMENT",
        "amount": 1000,
        "nameOrig": "C123456789",
        "oldbalanceOrg": 50000,
        "nameDest": "M987654321",
        "oldbalanceDest": 10000,
    }


def test_score_rejects_missing_api_key(client, db_session):
    response = client.post(
        "/api/score",
        json=transaction_payload(),
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or missing API key"
    assert db_session.query(Decision).count() == 0


def test_score_rejects_invalid_api_key(client, db_session):
    response = client.post(
        "/api/score",
        headers={"X-API-Key": "invalid-key"},
        json=transaction_payload(),
    )

    assert response.status_code == 401
    assert db_session.query(Decision).count() == 0


def test_score_rejects_inactive_api_key(client, db_session):
    stored_key = db_session.query(APIKey).one()
    stored_key.active = False
    db_session.commit()

    response = client.post(
        "/api/score",
        headers={"X-API-Key": "test-client-api-key"},
        json=transaction_payload(),
    )

    assert response.status_code == 401
    assert db_session.query(Decision).count() == 0


def test_score_accepts_valid_api_key(client):
    response = client.post(
        "/api/score",
        headers={"X-API-Key": "test-client-api-key"},
        json=transaction_payload(),
    )

    assert response.status_code == 200
