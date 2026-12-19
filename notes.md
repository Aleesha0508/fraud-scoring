## Day 2 — Feature Engineering, XGBoost & Explainability

### 1. Feature Engineering
- Implemented 17 static transaction features.
- Implemented origin and destination velocity features over 1, 6 and 24 steps.
- Ensured velocity features use only strictly earlier transactions.
- Implemented streaming feature generation with persistent account histories.
- Processed 6,362,620 transactions into 65 Parquet files.
- Verified streaming features against the original implementation.
- No missing or infinite feature values found.

### 2. XGBoost Experiments
- Trained multiple XGBoost models and compared feature sets.
- Identified post-transaction features that could create unrealistic shortcuts.
- Selected the pre-transaction feature model with 22 features.
- Validation PR-AUC: 0.8844.

### 3. Threshold Selection
Selected validation threshold: 0.94921416.

- Precision: 90.04%
- Recall: 74.55%

These are validation results; the threshold is provisional.

### 4. SHAP Explainability
- Implemented SHAP TreeExplainer.
- Generated local explanations for five flagged validation transactions.
- Generated a global SHAP summary plot.
- `amount_to_balance_ratio` was the most influential feature in the sampled validation data.
- Saved plot at `reports/shap_summary.png`.

### 5. Model Persistence
Saved:
- `models/fraud_xgboost.json`
- `models/model_metadata.json`
- `reports/model_card.md`

### 6. Shuffled-Label Leakage Test
- Randomly shuffled training labels.
- Kept validation labels unchanged.
- Shuffled-label validation PR-AUC: 0.000371.
- Validation fraud prevalence: 0.000553.
- Original model validation PR-AUC: 0.8844.

The shuffled-label experiment showed no evidence of a strong unintended predictive signal under this diagnostic.

### 7. Limitations
- PaySim is a synthetic dataset.
- Validation contains 558 fraud cases.
- Fraud prevalence differs across chronological splits.
- Test-set generalisation has not yet been evaluated.
- Real-world availability of all input features must be verified.


## Day 4 — Redis-Based Real-Time Velocity & Batch Scoring

### 1. Redis Integration
- Integrated Redis as the persistent, shared storage layer for transaction velocity history.
- Used Redis Sorted Sets to maintain transaction histories for origin and destination accounts.
- Origin keys follow the format `vel:orig:{nameOrig}`.
- Destination keys follow the format `vel:dest:{nameDest}`.
- Used transaction step as the sorted-set score.
- Stored transaction ID and amount as the sorted-set member.
- Configured a default Redis TTL of 604800 seconds (7 days).

### 2. Atomic Velocity Feature Calculation
- Implemented an atomic Lua script to calculate velocity features and update account histories.
- Calculated origin and destination transaction counts and amount sums over windows of 1, 6 and 24 steps.
- Used the interval `[s-w, s)` to ensure only strictly earlier transactions contribute to the current transaction's velocity features.
- Excluded transactions occurring at the same step.
- Trimmed expired history to limit Redis storage growth.
- Refreshed key expiration after updates.
- Preserved all 12 velocity feature names expected by the existing model.

### 3. Redis Reliability
- Configured short Redis connection and socket timeouts of 100 ms.
- Implemented degraded-mode handling for Redis connection failures.
- When Redis is unavailable, velocity features are zero-filled and the API continues scoring.
- Added a circuit breaker with a 5-second recovery interval.
- Redis availability is exposed through the `/api/health` endpoint.
- The API can start even when Redis is unavailable.

### 4. Database Changes
- Added a `degraded` Boolean column to the `fraud_decisions` table.
- Created and applied an Alembic migration.
- Applied the migration to both development and test databases.
- Persisted whether each scoring decision was produced in degraded mode.

### 5. Batch Scoring API
- Implemented `POST /api/score/batch`.
- Accepted batches containing 1–500 transactions.
- Processed transactions chronologically by step.
- Preserved original input order in the response.
- Continued processing when an individual transaction failed.
- Persisted successful decisions using a single database commit per batch.
- Returned per-transaction results, degraded count and total batch latency.

### 6. Redis and In-Memory Parity Testing
- Compared Redis velocity calculations against the existing in-memory `VelocityTracker`.
- Generated 1,000 deterministic transactions across 100 steps.
- Used repeated origin and destination accounts.
- Shuffled transactions within each step.
- Compared all 12 velocity features across the 1-, 6- and 24-step windows.
- Verified that Redis and the in-memory implementation produced matching results within numerical tolerance.
- Parity test passed for all 1,000 transactions.

### 7. Redis Outage and Recovery Testing
- Simulated Redis unavailability using an unreachable Redis port.
- Verified that single-transaction scoring continued successfully.
- Verified that batch scoring continued successfully.
- Confirmed that scoring responses included `degraded: true`.
- Verified that the circuit breaker opened after a Redis failure.
- Confirmed that `/api/health` reported Redis as down while the API remained operational.
- Manually stopped the Redis service and verified that the API continued operating.
- Successfully scored a transaction during the manual outage with HTTP 200.
- Restarted Redis and verified that `/api/health` reported Redis as up.

### 8. Regression Testing
- Ran the complete test suite after Redis integration.
- Total tests: 27.
- Passed: 27.
- Failed: 0.
- Existing authentication, feature engineering, scoring, schema, health and in-memory velocity tests continued passing.

### 9. Limitations and Engineering Considerations
- PaySim is a synthetic dataset; production performance is not established.
- Zero-filled velocity features during Redis outages create a feature-distribution difference from model training. Predictions in degraded mode should therefore be treated with caution.
- Transactions missed during a Redis outage are not automatically backfilled after recovery.
- The circuit breaker may continue returning degraded results until its recovery interval expires.
- Redis and PostgreSQL updates are not part of one distributed transaction. A failed database commit after a Redis update can leave velocity history advanced.
- Redis history for transactions significantly out of order may be incomplete because old entries are trimmed relative to the newest observed step.
- The model, its 22-feature configuration and the selected validation threshold were not changed during Day 4.
