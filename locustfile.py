
import os
import uuid
import random

from locust import HttpUser, task


class FraudScoringUser(HttpUser):
    """Simulates clients sending continuous fraud-scoring requests."""

    # No artificial wait: measure the API under continuous request load.
    wait_time = lambda self: 0

    def on_start(self):
        self.api_key = os.getenv("LOCUST_API_KEY")

        if not self.api_key:
            raise RuntimeError(
                "LOCUST_API_KEY is missing. Load your .env before starting Locust."
            )

        self.headers = {
            "X-API-Key": self.api_key,
            "Content-Type": "application/json",
        }

        self.transaction_counter = 0

    @task
    def score_transaction(self):
        self.transaction_counter += 1

        payload = {
            "transaction_id": str(uuid.uuid4()),
            "step": self.transaction_counter,
            "type": random.choice(
                ["TRANSFER", "CASH_OUT", "PAYMENT", "DEBIT", "CASH_IN"]
            ),
            "amount": round(random.uniform(100, 100000), 2),
            "nameOrig": f"C{uuid.uuid4().hex[:12]}",
            "oldbalanceOrg": round(random.uniform(10000, 500000), 2),
            "nameDest": f"M{uuid.uuid4().hex[:12]}",
            "oldbalanceDest": round(random.uniform(0, 500000), 2),
        }

        with self.client.post(
            "/api/score",
            json=payload,
            headers=self.headers,
            name="/api/score",
            catch_response=True,
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(
                    f"HTTP {response.status_code}: {response.text[:200]}"
                )
