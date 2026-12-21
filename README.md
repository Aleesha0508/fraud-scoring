# Real-Time Fraud Scoring System

A Dockerized transaction fraud-risk scoring service built with **FastAPI, XGBoost, Redis, and PostgreSQL**. It supports individual and batch scoring, SHAP-based explanations, persistent decision records, admin analytics, and Population Stability Index (PSI) drift monitoring.

> **Dataset notice:** The model was developed using PaySim, a synthetic mobile-money transaction dataset. It does not contain real financial transactions. Results on this dataset do not establish performance on real-world financial fraud.

## Highlights

- XGBoost model using 22 pre-transaction features.
- Individual scoring and batch scoring (up to 500 transactions per request).
- Redis-backed historical account-activity features.
- SHAP explanations for transactions classified as `flag`.
- PostgreSQL persistence for scoring decisions.
- Separate API-key authentication for client scoring and admin analytics.
- Admin statistics: decision counts, flag/degraded rates, latency percentiles, model-version breakdowns, hourly activity, and PSI.
- Docker Compose stack containing the API, PostgreSQL, and Redis.
- Pytest suite and GitHub Actions CI.

## Architecture

![Fraud Scoring System Architecture](reports/architecture.png)

Clients send authenticated transactions to the FastAPI service. The service builds historical activity features using Redis, scores transactions with the loaded XGBoost model, generates SHAP explanations for flagged predictions, and persists successful decisions in PostgreSQL. The admin endpoint reads stored decisions to calculate operational statistics and PSI drift indicators.

## Dataset and Model

**Dataset:** [PaySim](https://www.kaggle.com/datasets/ealaxi/paysim1)

| Dataset statistic | Value |
|---|---:|
| Transactions processed | 6,362,620 |
| Fraudulent transactions | 8,213 |
| Fraud prevalence | 0.1291% |
| Model | XGBoost binary classifier |
| Model input features | 22 |

In this dataset, fraudulent transactions occur in the `TRANSFER` and `CASH_OUT` categories.

### Chronological split

| Split | Steps | Transactions | Fraud cases |
|---|---:|---:|---:|
| Training | 1–301 | 4,104,531 | 3,405 |
| Validation | 302–355 | 1,009,353 | 558 |
| Test | 356–743 | 1,248,736 | 4,250 |

The model and decision threshold were selected using training and validation data. The chronological test period remained held out until final evaluation.

### Validation performance

| Metric | Result |
|---|---:|
| PR-AUC | 0.8844 |
| Selected threshold | 0.94921416 |
| Precision | 90.04% |
| Recall | 74.55% |

The threshold was selected on validation data to target at least 90% precision.

### Held-out test performance

The frozen model and validation-selected threshold were evaluated on the later chronological test period.

| Metric | XGBoost |
|---|---:|
| PR-AUC | 0.9653 |
| Precision | 97.99% |
| Recall | 76.89% |
| F1 score | 0.8617 |
| True positives | 3,268 |
| False positives | 67 |
| False negatives | 982 |
| Flagged transactions | 3,335 |

The threshold was not retuned on the test set.

### Logistic regression baseline

A logistic regression baseline was evaluated using the same 22 pre-transaction features and chronological split.

| Metric | Logistic Regression | XGBoost |
|---|---:|---:|
| PR-AUC | 0.4012 | 0.9653 |
| Precision | 93.00% | 97.99% |
| Recall | 24.99% | 76.89% |
| F1 score | 0.3939 | 0.8617 |
| False positives | 80 | 67 |
| Fraud detected | 1,062 | 3,268 |

**Threshold comparison caveat:** XGBoost used the threshold selected on validation data to target at least 90% precision. Logistic regression could not meet that target and instead used its best validation F1 threshold. Both models used the same feature set and held-out test period, but their threshold-selection strategies differ.

The test-set fraud prevalence was approximately 0.3403%, compared with approximately 0.0553% in validation. Precision and PR-AUC are prevalence-sensitive, so results should be interpreted in the context of this distribution difference.

These are results on synthetic PaySim data, not evidence of expected real-world fraud detection performance.

## Feature Engineering

The model uses 22 features available before the transaction decision.

### Static features

Examples include transaction amount, origin and destination account balances, log-transformed transaction amount, amount-to-balance ratio, and transaction-type indicators.

### Historical activity (velocity) features

Historical activity is calculated over windows of **1, 6, and 24 steps** for both origin and destination accounts. The features include historical transaction counts and historical transaction-amount sums.

The current transaction is excluded from its own historical features. Post-transaction information was excluded from the final model to avoid temporal data leakage.

The scoring service uses Redis for the historical activity store. If the velocity feature builder reports degraded operation, the response includes `degraded: true`.

## API

Interactive API documentation is available at `/docs` when the service is running.

### Authentication

Client scoring endpoints require an API key in the `X-API-Key` header. The admin statistics endpoint uses a separate `X-Admin-Key` header. A client key is not a substitute for the admin key.

### Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Check API and model availability |
| `POST` | `/api/score` | Score one transaction |
| `POST` | `/api/score/batch` | Score a batch of 1–500 transactions |
| `GET` | `/api/admin/stats` | Retrieve protected operational statistics and PSI results |

### Individual scoring

Example request:

```http
POST /api/score
X-API-Key: <your-client-api-key>
Content-Type: application/json
```

```json
{
  "step": 300,
  "type": "TRANSFER",
  "amount": 500000,
  "nameOrig": "C123456789",
  "oldbalanceOrg": 500000,
  "nameDest": "C987654321",
  "oldbalanceDest": 0
}
```

`transaction_id` is optional. If supplied, it must be a non-empty string of at most 128 characters. The request rejects unknown fields.

Example response (illustrative):

```json
{
  "score": 0.96,
  "decision": "flag",
  "reasons": [
    "Illustrative SHAP explanation"
  ],
  "model_version": "XGBoost Fraud Risk Scoring",
  "latency_ms": 12.5,
  "degraded": false
}
```

The actual score, explanation, model version, latency, and degraded status depend on the request and runtime. A `flag` decision means the score meets or exceeds the configured threshold; otherwise the decision is `allow`.

### Batch scoring

Use `POST /api/score/batch` with a `transactions` array containing between 1 and 500 transaction objects.

```http
POST /api/score/batch
X-API-Key: <your-client-api-key>
Content-Type: application/json
```

```json
{
  "transactions": [
    {
      "transaction_id": "txn-001",
      "step": 300,
      "type": "TRANSFER",
      "amount": 500000,
      "nameOrig": "C123456789",
      "oldbalanceOrg": 500000,
      "nameDest": "C987654321",
      "oldbalanceDest": 0
    },
    {
      "transaction_id": "txn-002",
      "step": 301,
      "type": "CASH_OUT",
      "amount": 120000,
      "nameOrig": "C123456780",
      "oldbalanceOrg": 150000,
      "nameDest": "C987654320",
      "oldbalanceDest": 30000
    }
  ]
}
```

Transactions are processed chronologically. When two transactions have the same step, their input order is preserved. Results are returned in the original input order and include each transaction's original `index` and `transaction_id`. If no ID is supplied, the service generates one.

The batch response includes per-transaction results, a `degraded_count`, and total batch `latency_ms`. A transaction-level scoring failure is represented by an `error` field for that result. Successful decisions are persisted together.

### Admin statistics and drift monitoring

The admin endpoint requires `X-Admin-Key`:

```http
GET /api/admin/stats?window_hours=24
X-Admin-Key: <your-admin-api-key>
```

`window_hours` defaults to 24 and accepts values from 1 to 720.

The response includes total and flagged decisions, flag rate, degraded decisions and rate, p50/p95/maximum scoring latency, statistics grouped by model version, decision counts grouped by hour, and PSI results for monitored features and model scores.

The admin flag rate is the proportion of stored decisions classified as `flag`; it is not a measurement of confirmed real-world fraud.

#### PSI interpretation

The drift monitor compares recent decision features and scores with a saved reference distribution.

| PSI | Interpretation |
|---:|---|
| Below 0.10 | Stable |
| 0.10 to below 0.25 | Watch |
| 0.25 or above | Drift |

A live PSI assessment requires at least **500 decisions** in the selected time window. Below that minimum, the endpoint reports `insufficient_data`; this is not evidence that the data is stable. Synthetic drift validation is documented in `reports/drift_validation.md`.

## Persistence and Security

- PostgreSQL stores scoring decisions, including the client, account identifier, feature values, score, decision, explanation reasons, model version, latency, and degraded status.
- SQLAlchemy handles database access and Alembic manages schema migrations.
- Client scoring and admin analytics use separate API keys.
- Admin-key comparison uses constant-time comparison.
- The production Compose override removes host port mappings for PostgreSQL and Redis while retaining the API port.
- Do not commit `.env` files or real credentials. The credentials shown in the base Compose file are development defaults and must not be reused in a production environment.

## Technology Stack

| Area | Technology |
|---|---|
| Language | Python 3.11 |
| API | FastAPI |
| Validation | Pydantic |
| Machine learning | XGBoost, scikit-learn |
| Explainability | SHAP |
| Data processing | Pandas, NumPy, PyArrow |
| Database | PostgreSQL 16 |
| ORM and migrations | SQLAlchemy, Alembic |
| Historical activity store | Redis 7 |
| Testing | Pytest |
| Load testing | Locust |
| Containers | Docker, Docker Compose |
| CI | GitHub Actions |

## Run Locally with Docker Compose

### Prerequisites

- Git
- Docker Desktop with Docker Compose

### 1. Clone the repository

```bash
git clone https://github.com/Aleesha0508/fraud-scoring.git
cd fraud-scoring
```

### 2. Configure environment variables

Create a local `.env` file from the example:

```bash
cp .env.example .env
```

Set a strong `ADMIN_API_KEY` in `.env`. Do not share or commit secret values.

The application configuration also supports `API_KEY` for compatibility with the authentication module. The current Compose file explicitly passes `ADMIN_API_KEY` to the API container; review the authentication configuration before adding or changing client-key environment variables.

### 3. Start the services

```bash
docker compose up -d --build
```

Check service status:

```bash
docker compose ps
```

### 4. Open the API

- Swagger UI: <http://localhost:8000/docs>
- Health check: <http://localhost:8000/api/health>

### 5. Stop the services

```bash
docker compose down
```

To also remove the persisted PostgreSQL volume and its data:

```bash
docker compose down -v
```

Use the last command only when you intentionally want to delete the local database volume.

### Production Compose override

The repository also includes `compose.prod.yaml`, which removes host port mappings for PostgreSQL and Redis while retaining the API port. Review the configuration and supply production-grade secrets and infrastructure settings before using it in any deployed environment.

## Run Tests

With the project's Python environment activated and dependencies installed:

```bash
python -m pytest -v
```

The current test suite result is **49 passed**. The suite covers request validation, authentication, scoring, feature engineering, velocity tracking, health checks, admin analytics, and drift calculations. Four dependency deprecation warnings were reported in the latest run.

## Reports and Artifacts

| File | Description |
|---|---|
| `models/fraud_xgboost.json` | Trained XGBoost model |
| `models/model_metadata.json` | Model metadata |
| `models/drift_reference.json` | Reference distributions used by PSI monitoring |
| `reports/model_card.md` | Model documentation |
| `reports/shap_summary.png` | Global SHAP summary |
| `reports/benchmark_summary.md` | Load-test benchmark summary |
| `reports/drift_report.md` | Drift-check report |
| `reports/drift_validation.md` | Synthetic drift validation results |

### Local API load-test benchmark

The scoring endpoint was benchmarked using Locust with continuous requests and no artificial wait time. Statistics were reset after ramp-up.

| Metric | 20 concurrent users | 30 concurrent users |
|---|---:|---:|
| Duration | 150 sec | 150 sec |
| Requests | 12,656 | 13,888 |
| Failed requests | 0 | 0 |
| Throughput | 86.29 req/s | 96.20 req/s |
| Average latency | 231.49 ms | 311.57 ms |
| p50 latency | 210 ms | 300 ms |
| p95 latency | 380 ms | 480 ms |
| p99 latency | 720 ms | 650 ms |
| Maximum latency | 1,243.81 ms | 1,339.61 ms |

Both runs completed without failed requests. Increasing concurrency from 20 to 30 users increased throughput by approximately 11.5%, while average and p95 latency also increased.

These measurements were collected locally on an Apple MacBook Air M2 using Docker Compose. They are development-machine benchmark results, not production capacity guarantees. The lower p99 in the 30-user run should not be interpreted as a consistent latency improvement.

See `reports/benchmark_summary.md` for the benchmark methodology and additional context.

## Limitations and Intended Use

- PaySim is synthetic and may not represent real transaction behaviour or fraud patterns.
- Model evaluation is based on a chronological held-out test period from the synthetic PaySim dataset.
- PSI is a distribution-shift indicator; it does not prove that model accuracy has improved or degraded.
- A live PSI result requires at least 500 decisions in the selected window.
- The selected classification threshold was frozen using validation data before held-out test evaluation.
- This is an educational machine-learning and backend-engineering prototype, not a production-ready financial fraud detection system.

## Future Work

- Evaluate the frozen model and threshold on the untouched chronological test set.
- Assess behaviour with representative, appropriately governed real-world data.
- Extend operational monitoring and deployment hardening.
- Evaluate concurrency and event-time ordering under more demanding workloads.
