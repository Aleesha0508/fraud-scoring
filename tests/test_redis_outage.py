
import time

import redis


API_HEADERS = {"X-API-Key": "test-client-api-key"}


def test_api_remains_available_when_redis_is_down(
    client,
    monkeypatch,
):
    store = client.app.state.redis_velocity_store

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

    start = time.perf_counter()

    response = client.post(
        "/api/score",
        headers=API_HEADERS,
        json=transaction,
    )

    elapsed = time.perf_counter() - start

    assert response.status_code == 200
    assert response.json()["degraded"] is True
    assert elapsed < 0.5

    assert store._is_circuit_open()

    batch_response = client.post(
        "/api/score/batch",
        headers=API_HEADERS,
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

    health_response = client.get("/api/health")

    assert health_response.status_code == 200
    assert health_response.json()["redis"] == "down"

    dead_client.close()
