
from datetime import datetime, timezone

from app.config import settings


def test_admin_stats_rejects_missing_key(client):
    response = client.get("/api/admin/stats")

    assert response.status_code == 401


def test_admin_stats_rejects_wrong_key(client, monkeypatch):
    monkeypatch.setattr(
        settings,
        "admin_api_key",
        "test-admin-secret",
    )

    response = client.get(
        "/api/admin/stats",
        headers={"X-Admin-Key": "wrong-key"},
    )

    assert response.status_code == 401


def test_admin_stats_rejects_client_api_key(client, monkeypatch):
    monkeypatch.setattr(
        settings,
        "admin_api_key",
        "test-admin-secret",
    )

    response = client.get(
        "/api/admin/stats",
        headers={"X-Admin-Key": "test-client-api-key"},
    )

    assert response.status_code == 401


def test_admin_stats_returns_empty_window(client, monkeypatch):
    monkeypatch.setattr(
        settings,
        "admin_api_key",
        "test-admin-secret",
    )

    response = client.get(
        "/api/admin/stats",
        headers={"X-Admin-Key": "test-admin-secret"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_decisions"] == 0
    assert data["flagged_decisions"] == 0
    assert data["fraud_rate"] == 0.0
    assert data["degraded_decisions"] == 0
    assert data["degraded_rate"] == 0.0
    assert data["latency_ms"]["p50"] is None
    assert data["latency_ms"]["p95"] is None
    assert data["latency_ms"]["max"] is None
    assert data["psi"]["status"] == "insufficient_data"
    assert data["psi"]["n"] == 0


def test_admin_stats_rejects_invalid_window(client, monkeypatch):
    monkeypatch.setattr(
        settings,
        "admin_api_key",
        "test-admin-secret",
    )

    response = client.get(
        "/api/admin/stats?window_hours=721",
        headers={"X-Admin-Key": "test-admin-secret"},
    )

    assert response.status_code == 422


from datetime import datetime, timezone

from app.models import Client, Decision, ModelVersion


def test_admin_stats_calculates_known_statistics(
    client,
    db_session,
    monkeypatch,
):
    monkeypatch.setattr(
        settings,
        "admin_api_key",
        "test-admin-secret",
    )

    test_client = (
        db_session.query(Client)
        .filter(Client.name == "Test Client")
        .one()
    )

    model = ModelVersion(
        name="admin-stats-test-model",
        metrics={},
        threshold=0.5,
        active=False,
    )
    db_session.add(model)
    db_session.flush()

    now = datetime.now(timezone.utc)

    test_decisions = [
        ("flag", 10.0, False),
        ("allow", 20.0, True),
        ("flag", 30.0, False),
        ("allow", 40.0, False),
    ]

    for decision_type, latency, degraded in test_decisions:
        db_session.add(
            Decision(
                client_id=test_client.id,
                account_id="test-account",
                features={"amount": 100.0},
                score=0.8 if decision_type == "flag" else 0.2,
                decision=decision_type,
                reasons=[],
                model_version_id=model.id,
                latency_ms=latency,
                degraded=degraded,
                created_at=now,
            )
        )

    db_session.commit()

    response = client.get(
        "/api/admin/stats",
        headers={"X-Admin-Key": "test-admin-secret"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total_decisions"] == 4
    assert data["flagged_decisions"] == 2
    assert data["fraud_rate"] == 0.5
    assert data["degraded_decisions"] == 1
    assert data["degraded_rate"] == 0.25

    assert data["latency_ms"]["p50"] == 25.0
    assert data["latency_ms"]["p95"] == 38.5
    assert data["latency_ms"]["max"] == 40.0

    model_stats = data["by_model_version"]["admin-stats-test-model"]
    assert model_stats["total_decisions"] == 4
    assert model_stats["flagged_decisions"] == 2
    assert model_stats["fraud_rate"] == 0.5
    assert model_stats["p95_latency_ms"] == 38.5

    assert data["psi"]["status"] == "insufficient_data"
    assert data["psi"]["n"] == 4

