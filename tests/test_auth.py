
from fastapi.testclient import TestClient

from app.main import app


def test_score_rejects_missing_api_key():
    with TestClient(app) as client:
        response = client.post(
            "/api/score",
            json={
                "step": 300,
                "type": "PAYMENT",
                "amount": 1000,
                "nameOrig": "C123456789",
                "oldbalanceOrg": 50000,
                "nameDest": "M987654321",
                "oldbalanceDest": 10000,
            },
        )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or missing API key"


def test_score_rejects_invalid_api_key():
    with TestClient(app) as client:
        response = client.post(
            "/api/score",
            headers={"X-API-Key": "invalid-key"},
            json={
                "step": 300,
                "type": "PAYMENT",
                "amount": 1000,
                "nameOrig": "C123456789",
                "oldbalanceOrg": 50000,
                "nameDest": "M987654321",
                "oldbalanceDest": 10000,
            },
        )

    assert response.status_code == 401
