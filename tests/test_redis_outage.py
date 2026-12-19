
import time

import redis

from app.config import settings


def test_api_remains_available_when_redis_is_down(
    client, monkeypatch
):
    store = client.app.state.redis_velocity_store

    # Simulate an unavailable Redis server.
    dead_client = redis.Redis.from_url(
        "redis://localhost:6399/15",
        decode_responses=True,
        socket_connect_timeout=0.1,
        socket_timeout=0.1,
    )

    monkeypatch.setattr(store, "client", dead_client)

    transaction = {
        "step": 300,
        "type": "PAYMENT",
        "amount": 1000,
        "nameOrig": "C_REDIS_OUTAGE",
        "oldbalanceOrg": 50000,
        "nameDest": "M_REDIS_OUTAGE",
        "oldbalanceDest": 10000,
    }

    # Single scoring should survive Redis failure.
    start = time.perf_counter()

    response = client.post(
        "/api/score",
        headers={"X-API-Key": settings.api_key},
        json=transaction,
    )

    elapsed = time.perf_counter() - start

    assert response.status_code == 200
    assert response.json()["degraded"] is True
    assert elapsed < 0.5

    # The circuit breaker should now be open.
    assert store._is_circuit_open()

    # Batch scoring should also remain operational.
    batch_response = client.post(
        "/api/score/batch",
        headers={"X-API-Key": settings.api_key},
        json={
            "transactions": [
                {
                    **transaction,
                    "step": 301,
                    "nameOrig": "C_REDIS_OUTAGE_2",
                }
            ]
        },
    )

    assert batch_response.status_code == 200

    batch_result = batch_response.json()

    assert batch_result["results"][0]["degraded"] is True
    assert batch_result["degraded_count"] == 1

    # Health endpoint should report Redis as down.
    health_response = client.get("/api/health")

    assert health_response.status_code == 200
    assert health_response.json()["redis"] == "down"

    dead_client.close()
