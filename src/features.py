
import numpy as np
import pandas as pd


# Fixed categories ensure the same feature columns during
# training, validation, testing, and future API predictions.
TYPE_CATEGORIES = [
    "CASH_IN",
    "CASH_OUT",
    "DEBIT",
    "PAYMENT",
    "TRANSFER",
]

TYPE_FEATURES = [f"type_{category}" for category in TYPE_CATEGORIES]

VELOCITY_FEATURES = [
    "dest_txn_count_1",
    "dest_amount_sum_1",
    "dest_txn_count_6",
    "dest_amount_sum_6",
    "dest_txn_count_24",
    "dest_amount_sum_24",
    "orig_txn_count_1",
    "orig_amount_sum_1",
    "orig_txn_count_6",
    "orig_amount_sum_6",
    "orig_txn_count_24",
    "orig_amount_sum_24",
]


def build_static_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Generate static transaction features.

    Does not modify the original dataframe.
    Does not use labels, account IDs, or timestamps.
    """

    required_columns = [
        "type",
        "amount",
        "oldbalanceOrg",
        "newbalanceOrig",
        "oldbalanceDest",
        "newbalanceDest",
    ]

    missing = set(required_columns) - set(df.columns)

    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    features = pd.DataFrame(index=df.index)

    # 1. Original numeric features
    numeric_columns = [
        "amount",
        "oldbalanceOrg",
        "newbalanceOrig",
        "oldbalanceDest",
        "newbalanceDest",
    ]

    for column in numeric_columns:
        features[column] = df[column].astype("float32")

    # 2. Existing Day 1 engineered features
    features["delta_orig"] = (
        df["newbalanceOrig"] - df["oldbalanceOrg"]
    )

    features["delta_dest"] = (
        df["newbalanceDest"] - df["oldbalanceDest"]
    )

    features["log_amount"] = np.log1p(df["amount"])

    # 3. New balance error features
    features["error_orig"] = (
        df["oldbalanceOrg"]
        - df["amount"]
        - df["newbalanceOrig"]
    )

    features["error_dest"] = (
        df["oldbalanceDest"]
        + df["amount"]
        - df["newbalanceDest"]
    )

    # 4. Transaction amount relative to sender balance
    features["amount_to_balance_ratio"] = (
        df["amount"] / (df["oldbalanceOrg"] + 1)
    )

    # 5. Account emptied indicator
    features["account_emptied"] = (
        df["newbalanceOrig"] == 0
    ).astype("int8")

    # 6. One-hot encode transaction type
    type_dummies = pd.get_dummies(
        df["type"],
        prefix="type",
        dtype="int8",
    )

    type_dummies = type_dummies.reindex(
        columns=TYPE_FEATURES,
        fill_value=0,
    )

    features = pd.concat(
        [features, type_dummies],
        axis=1,
    )

    # Reduce memory consumption
    features = features.astype("float32")

    return features


def build_pre_transaction_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Generate static features available before a transaction is completed.

    Does not use post-transaction balances, labels, account IDs,
    or timestamps.
    """

    required_columns = [
        "type",
        "amount",
        "oldbalanceOrg",
        "oldbalanceDest",
    ]

    missing = set(required_columns) - set(df.columns)

    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    features = pd.DataFrame(index=df.index)

    # 1. Original pre-transaction numeric features
    numeric_columns = [
        "amount",
        "oldbalanceOrg",
        "oldbalanceDest",
    ]

    for column in numeric_columns:
        features[column] = df[column].astype("float32")

    # 2. Engineered pre-transaction features
    features["log_amount"] = np.log1p(df["amount"])

    features["amount_to_balance_ratio"] = (
        df["amount"] / (df["oldbalanceOrg"] + 1)
    )

    # 3. One-hot encode transaction type
    type_dummies = pd.get_dummies(
        df["type"],
        prefix="type",
        dtype="int8",
    )

    type_dummies = type_dummies.reindex(
        columns=TYPE_FEATURES,
        fill_value=0,
    )

    features = pd.concat(
        [features, type_dummies],
        axis=1,
    )

    return features.astype("float32")


def _add_velocity_features(
    df: pd.DataFrame,
    account_column: str,
    prefix: str,
    windows=(1, 6, 24),
) -> pd.DataFrame:
    """
    Calculate historical transaction counts and amounts per account.

    Window: [current_step - window, current_step)

    Transactions at the current step are excluded.
    Original row order and index are preserved.
    """

    required = [account_column, "step", "amount"]
    missing = set(required) - set(df.columns)

    if missing:
        raise ValueError(f"Missing columns: {missing}")

    windows = tuple(windows)

    if any(not isinstance(w, (int, np.integer)) or w <= 0 for w in windows):
        raise ValueError("All windows must be positive integers.")

    n = len(df)

    result = pd.DataFrame(index=df.index)

    # Allocate output arrays. Accounts with only one transaction
    # automatically retain zero historical activity.
    output = {}

    for window in windows:
        output[f"{prefix}_txn_count_{window}"] = np.zeros(
            n, dtype=np.float32
        )
        output[f"{prefix}_amount_sum_{window}"] = np.zeros(
            n, dtype=np.float32
        )

    # Identify accounts appearing more than once.
    repeated_mask = df[account_column].duplicated(keep=False).to_numpy()
    repeated_positions = np.flatnonzero(repeated_mask)

    if len(repeated_positions) == 0:
        return pd.DataFrame(output, index=df.index)

    # Group only repeated accounts instead of processing every account.
    repeated_accounts = df[account_column].iloc[repeated_positions]

    groups = repeated_accounts.groupby(
        repeated_accounts,
        sort=False,
    ).indices

    steps_all = df["step"].to_numpy()
    amounts_all = df["amount"].to_numpy(dtype=np.float64)

    for local_positions in groups.values():

        # Convert subset positions back to original dataframe positions.
        positions = repeated_positions[local_positions]

        account_steps = steps_all[positions]
        account_amounts = amounts_all[positions]

        # Sort once per account, not once per window.
        order = np.lexsort((positions, account_steps))

        sorted_positions = positions[order]
        sorted_steps = account_steps[order]
        sorted_amounts = account_amounts[order]

        # Prefix sums allow efficient historical amount calculations.
        prefix_sum = np.empty(len(sorted_amounts) + 1, dtype=np.float64)
        prefix_sum[0] = 0.0
        np.cumsum(sorted_amounts, dtype=np.float64, out=prefix_sum[1:])

        for window in windows:

            left = np.searchsorted(
                sorted_steps,
                sorted_steps - window,
                side="left",
            )

            # Excludes transactions at the current step.
            right = np.searchsorted(
                sorted_steps,
                sorted_steps,
                side="left",
            )

            output[f"{prefix}_txn_count_{window}"][sorted_positions] = (
                right - left
            )

            output[f"{prefix}_amount_sum_{window}"][sorted_positions] = (
                prefix_sum[right] - prefix_sum[left]
            )

    return pd.DataFrame(output, index=df.index)


def add_destination_velocity_features(
    df: pd.DataFrame,
    windows=(1, 6, 24),
) -> pd.DataFrame:
    """Historical incoming transaction features per destination."""

    return _add_velocity_features(
        df=df,
        account_column="nameDest",
        prefix="dest",
        windows=windows,
    )


def add_origin_velocity_features(
    df: pd.DataFrame,
    windows=(1, 6, 24),
) -> pd.DataFrame:
    """Historical outgoing transaction features per origin."""

    return _add_velocity_features(
        df=df,
        account_column="nameOrig",
        prefix="orig",
        windows=windows,
    )

def assemble_model_features(
    static_features: pd.DataFrame,
    velocity_features: pd.DataFrame,
    expected_features: list[str],
) -> pd.DataFrame:
    """
    Combine static and velocity features and enforce
    the exact feature order expected by the trained model.
    """

    missing = set(expected_features) - (
        set(static_features.columns) | set(velocity_features.columns)
    )

    if missing:
        raise ValueError(f"Missing model features: {missing}")

    combined = pd.concat(
        [static_features, velocity_features],
        axis=1,
    )

    if combined.columns.duplicated().any():
        raise ValueError("Duplicate feature columns detected.")

    extra = set(combined.columns) - set(expected_features)

    if extra:
        raise ValueError(f"Unexpected model features: {extra}")

    # Enforce training-time feature order.
    combined = combined[expected_features]

    return combined.astype("float32")