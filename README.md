# Real-Time Fraud Scoring System

A machine learning-powered fraud risk scoring service that evaluates financial transactions using XGBoost, historical account activity, and SHAP explainability.

Built with Python, FastAPI, PostgreSQL, SQLAlchemy, and XGBoost.

> **Dataset notice:** This project uses PaySim, a synthetic mobile-money transaction dataset. It does not contain real financial transactions and the results should not be interpreted as evidence of real-world fraud detection performance.

## System Architecture

![Fraud Scoring System Architecture](reports/architecture.png)

## Model and Dataset

**Dataset:** PaySim (Kaggle)

| Metric | Value |
|---|---:|
| Total transactions | 6,362,620 |
| Fraudulent transactions | 8,213 |
| Fraud prevalence | 0.1291% |
| Model | XGBoost binary classifier |
| Model features | 22 |

Fraudulent transactions occur in the `TRANSFER` and `CASH_OUT` transaction categories in this dataset.

### Chronological data split
D
| Split | Steps | Transactions | Fraud cases |
|---|---|---:|---:|
| Training | 1–301 | 4,104,531 | 3,405 |
| Validation | 302–355 | 1,009,353 | 558 |
| Test | 356–743 | 1,248,736 | 4,250 |

The test period was kept separate from model selection.

## Feature Engineering

The model uses 22 pre-transaction features.

**Static features**
- Transaction amount
- Original account balance
- Destination account balance
- Log-transformed transaction amount
- Amount-to-balance ratio
- Transaction type indicators

**Velocity features**

Historical account activity is calculated over three windows:

- 1 step
- 6 steps
- 24 steps

For both origin and destination accounts, the system calculates:
- Historical transaction count
- Historical transaction amount sum

Velocity calculations use historical transactions only. Transactions from the current step are excluded from their own historical features.

Post-transaction information was excluded from the final model to avoid temporal data leakage.

## Model Performance

Validation results for the selected XGBoost model:

| Metric | Result |
|---|---:|
| PR-AUC | 0.8844 |
| Selected threshold | 0.94921416 |
| Precision | 90.04% |
| Recall | 74.55% |

The threshold was selected on validation data to target at least 90% precision.

The model also underwent a shuffled-label diagnostic, which produced near-random validation performance.

**Important:** These are validation results, not test-set results. Test-set generalisation has not yet been evaluated.

## Explainability

SHAP TreeExplainer is used to explain flagged transactions.

The API returns up to three positive SHAP contributors for flagged predictions, helping identify features that increased the model's fraud-risk output.

Global feature importance is available in:

`reports/shap_summary.png`

Individual explanations are expressed as SHAP contributions, not direct percentage-point changes in fraud probability.

## Backend and API

The scoring service is implemented using FastAPI.

### Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/health` | Checks API and model availability |
| POST | `/api/score` | Scores a transaction |

The scoring endpoint requires an API key through the `X-API-Key` request header.

### Example transaction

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

### Example response

```json
{
  "score": 0.96,
  "decision": "flag",
  "reasons": [
    "amount_to_balance_ratio increased fraud risk (SHAP: 0.XXXX)"
  ],
  "model_version": "XGBoost Fraud Risk Scoring",
  "latency_ms": 12.5
}
```

The response above is illustrative; actual scores, explanations, and latency depend on the input and runtime.

### Decision logic

- `allow`: predicted fraud probability is below the configured threshold.
- `flag`: predicted fraud probability meets or exceeds the configured threshold.

## Database and Persistence

PostgreSQL stores scoring decisions.

Each persisted record includes:
- Transaction type
- Transaction amount
- Fraud score
- Decision
- Model version
- Scoring latency
- Timestamp

SQLAlchemy handles database operations, while Alembic manages schema migrations.

Database failures trigger rollback and a controlled HTTP 503 response.

## Technology Stack

| Component | Technology |
|---|---|
| Language | Python 3.11 |
| API framework | FastAPI |
| Validation | Pydantic |
| Machine learning | XGBoost, Scikit-learn |
| Explainability | SHAP |
| Data processing | Pandas, NumPy, PyArrow |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Authentication | API key authentication |
| Testing | Pytest |

## Project Structure

```text
fraud-scoring/
│
├── app/
│   ├── routers/
│   │   ├── health.py
│   │   └── score.py
│   ├── auth.py
│   ├── config.py
│   ├── database.py
│   ├── main.py
│   ├── model_loader.py
│   ├── models.py
│   ├── schemas.py
│   ├── scoring.py
│   └── velocity.py
│
├── src/
│   ├── explain.py
│   ├── features.py
│   └── streaming_features.py
│
├── models/
│   ├── fraud_xgboost.json
│   └── model_metadata.json
│
├── notebooks/
│   ├── 01_explore_and_baseline.ipynb
│   └── 02_features_xgboost.ipynb
│
├── reports/
│   ├── architecture.png
│   ├── model_card.md
│   └── shap_summary.png
│
├── tests/
│   ├── conftest.py
│   ├── test_auth.py
│   ├── test_features.py
│   ├── test_health.py
│   ├── test_schemas.py
│   ├── test_scoring.py
│   └── test_velocity.py
│
├── alembic/
├── alembic.ini
├── requirements.txt
├── .env.example
├── notes.md
└── README.md
```

## Local Setup

### 1. Clone the repository

```bash
git clone <your-repository-url>
cd fraud-scoring
```

### 2. Create a virtual environment

Python 3.11 is recommended.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

```bash
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file using `.env.example` as a reference.

```env
API_KEY=your-generated-secret-key
```

Generate a strong API key locally. Never commit `.env` or expose your API key.

### 5. Set up PostgreSQL

Install and start PostgreSQL, then create the application and test databases:

```sql
CREATE DATABASE fraud_scoring;
CREATE DATABASE fraud_scoring_test;
```

The current database configuration uses:

```text
postgresql://localhost:5432/fraud_scoring
```

### 6. Run database migrations

```bash
alembic upgrade head
```

### 7. Start the API

```bash
uvicorn app.main:app --reload
```

Interactive API documentation:

`http://127.0.0.1:8000/docs`

Health endpoint:

`http://127.0.0.1:8000/api/health`

## Running Tests

Run the complete test suite:

```bash
python -m pytest -v
```

The tests cover:
- Request validation
- Static and velocity feature engineering
- Health endpoint
- API key authentication
- Fraud scoring and database persistence
- Flagged transaction explanations
- Database failure handling
- Velocity history and chronological ordering

## Current Limitations

- The dataset is synthetic and may not represent real transaction behaviour.
- Test-set generalisation has not yet been evaluated.
- The velocity tracker currently uses in-memory state and resets when the application restarts.
- Transactions must arrive in nondecreasing chronological step order.
- The current tracker is intended for a single-process prototype; multi-worker deployment requires shared state.
- The selected decision threshold is provisional.
- Production deployment would require further work on concurrency, distributed state, monitoring, and operational reliability.

## Future Improvements

- Redis-backed distributed velocity tracking.
- Concurrent request handling and event-time ordering.
- Model evaluation on the untouched chronological test set.
- Containerization using Docker.
- CI/CD and automated deployment.
- Monitoring for model drift and changing fraud patterns.

## Intended Use

This project is an educational machine learning and backend engineering prototype for transaction fraud-risk scoring. It is not a production-ready financial fraud detection system.


## Architecture

```mermaid
flowchart TD
    A[Client] -->|API Key| B[FastAPI]
    B --> C[XGBoost Model]
    B --> D[(PostgreSQL)]
    B --> E[(Redis)]
    F[Admin] -->|Admin API Key| B
    B --> G[PSI Drift Monitor]
    G --> D
    G --> H[Drift Reference]
```

### Security

- FastAPI is the only publicly exposed service.
- PostgreSQL and Redis are accessible only inside the Docker network.
- Client and admin authentication use separate API keys.
- Admin authentication uses constant-time key comparison.
- Never expose database or Redis ports publicly.


## Performance Benchmark

Baseline Locust benchmark:

| Metric | Result |
|---|---:|
| Requests | 190 |
| Failed requests | 0 |
| Failure rate | 0% |
| Requests per second | 3.206 |
| Average latency | 38.59 ms |
| p50 latency | 28 ms |
| p95 latency | 54 ms |
| p99 latency | 400 ms |

## Drift Monitoring

- Population Stability Index (PSI) monitors changes in model input features and scores.
- PSI below 0.10: Stable.
- PSI from 0.10 to below 0.25: Watch.
- PSI 0.25 or above: Drift.
- At least 500 decisions are required for a live PSI assessment.
- Synthetic drift validation passed all four checks.
- The model was not retrained during drift monitoring.

## Run Locally

Requirements: Python 3.11+, Docker Desktop, Docker Compose.

1. Clone the repository.
2. Create `.env` using `.env.example`.
3. Set `API_KEY` and `ADMIN_API_KEY`.
4. Start the application:

```bash
docker compose up -d --build
```

5. Open Swagger UI:

http://localhost:8000/docs

6. Run tests:

```bash
python -m pytest -v
```

## Dataset Disclaimer

The fraud detection model was trained and evaluated using the synthetic PaySim mobile money transaction dataset. Results on synthetic data do not guarantee performance on real-world financial transactions.
