
def test_health_endpoint(client):
    response = client.get("/api/health")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "ok"
    assert data["model_loaded"] is True
    assert data["model_features"] == 22
    assert data["model_name"] == "XGBoost Fraud Risk Scoring"
