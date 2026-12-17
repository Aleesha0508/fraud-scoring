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