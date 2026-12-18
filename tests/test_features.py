
import pandas as pd

from src.features import (
    VELOCITY_FEATURES,
    build_pre_transaction_features,
)


def test_static_feature_shape():
    df = pd.DataFrame([
        {
            "type": "TRANSFER",
            "amount": 500000,
            "oldbalanceOrg": 500000,
            "oldbalanceDest": 0,
        }
    ])

    features = build_pre_transaction_features(df)

    assert features.shape == (1, 10)


def test_static_feature_columns():
    df = pd.DataFrame([
        {
            "type": "PAYMENT",
            "amount": 1000,
            "oldbalanceOrg": 50000,
            "oldbalanceDest": 10000,
        }
    ])

    features = build_pre_transaction_features(df)

    expected_columns = [
        "amount",
        "oldbalanceOrg",
        "oldbalanceDest",
        "log_amount",
        "amount_to_balance_ratio",
        "type_CASH_IN",
        "type_CASH_OUT",
        "type_DEBIT",
        "type_PAYMENT",
        "type_TRANSFER",
    ]

    assert list(features.columns) == expected_columns


def test_velocity_feature_names():
    assert len(VELOCITY_FEATURES) == 12
    assert len(set(VELOCITY_FEATURES)) == 12


def test_one_hot_encoding():
    df = pd.DataFrame([
        {
            "type": "TRANSFER",
            "amount": 500000,
            "oldbalanceOrg": 500000,
            "oldbalanceDest": 0,
        }
    ])

    features = build_pre_transaction_features(df)

    assert features.iloc[0]["type_TRANSFER"] == 1
    assert features.iloc[0]["type_PAYMENT"] == 0
