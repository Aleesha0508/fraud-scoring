
from collections import defaultdict, deque

import numpy as np
import pandas as pd

from src.features import build_static_features
from pathlib import Path
import heapq

# Historical windows measured in simulation steps.
WINDOWS = (1, 6, 24)

# Number of transactions read per CSV batch.
CHUNK_SIZE = 100_000

# Features that identify the account involved in each transaction.
ACCOUNT_COLUMNS = {
    "dest": "nameDest",
    "orig": "nameOrig",
}





def calculate_account_history(
    batch,
    account_column,
    prefix,
    history,
    windows=WINDOWS,
    expiry_heap=None,
    token_counter=None,
):
    """
    Calculate historical account features.

    Uses the interval [current_step - window, current_step).
    All transactions from the same step are excluded from
    one another's historical features.
    """

    if expiry_heap is None:
        expiry_heap = []

    if token_counter is None:
        token_counter = [0]

    windows = tuple(sorted(windows))
    max_window = max(windows)

    n = len(batch)

    steps = batch["step"].to_numpy()
    accounts = batch[account_column].to_numpy()
    amounts = batch["amount"].to_numpy(dtype=np.float64)

    result = {}

    for window in windows:
        result[f"{prefix}_txn_count_{window}"] = np.zeros(
            n, dtype=np.float32
        )
        result[f"{prefix}_amount_sum_{window}"] = np.zeros(
            n, dtype=np.float32
        )

    for current_step in np.unique(steps):

        # 1. Remove transactions that have expired.
        while expiry_heap and expiry_heap[0][0] <= current_step:

            _, account, token = heapq.heappop(expiry_heap)

            account_history = history.get(account)

            if account_history and account_history[0][2] == token:

                account_history.popleft()

                if not account_history:
                    history.pop(account, None)

        # 2. Group current-step transactions by account.
        positions_by_account = {}

        current_positions = np.flatnonzero(steps == current_step)

        for position in current_positions:
            account = accounts[position]

            positions_by_account.setdefault(
                account, []
            ).append(position)

        # 3. Calculate historical features.
        # Do not add current-step transactions yet.
        for account, positions in positions_by_account.items():

            account_history = history.get(account)

            if not account_history:
                continue

            previous_steps = np.fromiter(
                (item[0] for item in account_history),
                dtype=np.int64,
            )

            previous_amounts = np.fromiter(
                (item[1] for item in account_history),
                dtype=np.float64,
            )

            cumulative_amounts = np.cumsum(previous_amounts)

            for window in windows:

                start = np.searchsorted(
                    previous_steps,
                    current_step - window,
                    side="left",
                )

                count = len(account_history) - start

                amount_sum = (
                    cumulative_amounts[-1]
                    - (
                        cumulative_amounts[start - 1]
                        if start > 0 else 0
                    )
                )

                result[f"{prefix}_txn_count_{window}"][positions] = count

                result[f"{prefix}_amount_sum_{window}"][positions] = (
                    amount_sum
                )

        # 4. Add current-step transactions after all calculations.
        for account, positions in positions_by_account.items():

            account_history = history.setdefault(account, deque())

            for position in positions:

                token_counter[0] += 1
                token = token_counter[0]

                account_history.append(
                    (current_step, amounts[position], token)
                )

                expiry_step = current_step + max_window + 1

                heapq.heappush(
                    expiry_heap,
                    (expiry_step, account, token),
                )

    return pd.DataFrame(result, index=batch.index)







def process_csv_in_chunks(
    input_path: str,
    output_dir: str = "data/processed",
    chunk_size: int = CHUNK_SIZE,
):
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # Persistent account histories across batches
    dest_history = {}
    orig_history = {}

    # Persistent expiry heaps
    dest_expiry = []
    orig_expiry = []

    # Persistent token counters — important!
    dest_token = [0]
    orig_token = [0]

    reader = pd.read_csv(input_path, chunksize=chunk_size)

    pending = None
    chunk_number = 0
    previous_step = None

    def process_batch(batch):
        nonlocal chunk_number

        if batch.empty:
            return

        static_features = build_static_features(batch)

        dest_features = calculate_account_history(
            batch=batch,
            account_column="nameDest",
            prefix="dest",
            history=dest_history,
            expiry_heap=dest_expiry,
            token_counter=dest_token,
        )

        orig_features = calculate_account_history(
            batch=batch,
            account_column="nameOrig",
            prefix="orig",
            history=orig_history,
            expiry_heap=orig_expiry,
            token_counter=orig_token,
        )

        features = pd.concat(
            [static_features, dest_features, orig_features],
            axis=1,
        )

        features["step"] = batch["step"].to_numpy()
        features["isFraud"] = batch["isFraud"].to_numpy()

        if features.shape[1] != 31:
            raise ValueError(
                f"Expected 31 columns, got {features.shape[1]}"
            )

        output_file = output_path / f"features_{chunk_number:04d}.parquet"

        features.to_parquet(output_file, index=False)

        print(
            f"Saved chunk {chunk_number}: "
            f"{len(batch):,} rows -> {output_file}"
        )

        chunk_number += 1

    for chunk in reader:

        if not chunk["step"].is_monotonic_increasing:
            raise ValueError("Input chunk is not chronologically sorted.")

        if previous_step is not None:
            if chunk["step"].iloc[0] < previous_step:
                raise ValueError("Input is not globally chronologically sorted.")

        previous_step = chunk["step"].iloc[-1]

        if pending is not None:
            combined = pd.concat(
                [pending, chunk],
                ignore_index=True,
            )
        else:
            combined = chunk

        # Hold back the final step in case it continues
        # in the next CSV chunk.
        final_step = combined["step"].iloc[-1]

        ready = combined[combined["step"] < final_step]
        pending = combined[combined["step"] == final_step].copy()

        process_batch(ready)

    # Process the final pending step.
    if pending is not None:
        process_batch(pending)

    print(f"\nFeature generation complete: {chunk_number} chunks.")
