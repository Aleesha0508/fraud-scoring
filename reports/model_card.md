model_card = """
# Fraud Risk Scoring Model Card

## 1. Model Overview
- Model: XGBoost Binary Classifier
- Project: Fraud Risk Scoring Service
- Dataset: PaySim
- Task: Predict whether a financial transaction is fraudulent.
- Model type: Pre-transaction fraud scoring model.

## 2. Data
- Dataset size: 6,362,620 transactions
- Fraud cases: 8,213
- Fraud rate: 0.1291%
- Training period: Steps 1–301
- Validation period: Steps 302–355
- Test period: Steps 356–743 (not used for model selection)

## 3. Features
The model uses 22 pre-transaction features:
- Transaction amount and log amount
- Origin and destination account balances
- Amount-to-balance ratio
- Transaction type indicators
- Origin and destination transaction velocity
- Historical transaction counts and amounts over 1, 6 and 24 steps

Post-transaction features were excluded to avoid using information
that would not be available when scoring a transaction.

## 4. Validation Performance
- PR-AUC: 0.8844
- Selected threshold: 0.94921416
- Precision: 90.04%
- Recall: 74.55%

At this threshold, the validation model identified approximately
74.55% of fraud cases while maintaining approximately 90.04% precision.

## 5. Explainability
SHAP TreeExplainer was used for model explanations.

The global SHAP summary identified amount_to_balance_ratio
as the most influential feature in the sampled validation data.

Individual explanations were generated for five flagged transactions.

## 6. Limitations
- PaySim is a synthetic transaction dataset.
- Validation contains only 558 fraud cases.
- Fraud prevalence changes across chronological data splits.
- Validation metrics may not represent real-world performance.
- The selected threshold is provisional.
- Test-set generalisation has not yet been evaluated.
- Availability of all input features must be confirmed in a real
  transaction-processing environment.

## 7. Leakage Checks

A shuffled-label experiment was conducted.

- Training labels were randomly shuffled.
- Original validation labels were retained.
- Shuffled-label validation PR-AUC: 0.000371
- Validation fraud prevalence: 0.000553
- Original model validation PR-AUC: 0.8844

The shuffled-label model performed near the random baseline,
providing no evidence of a strong unintended predictive signal
under this diagnostic.

This test does not rule out all forms of data leakage.

## 8. Intended Use
This model is a prototype for fraud-risk scoring research and
development. It is not a production-ready fraud detection system.
"""

model_card_path = REPORTS_DIR / "model_card.md"

model_card_path.write_text(model_card.strip(), encoding="utf-8")

print("Model card saved:", model_card_path)