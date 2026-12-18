
from collections import defaultdict, deque

from src.features import VELOCITY_FEATURES


WINDOWS = (1, 6, 24)


class VelocityTracker:
    """
    Maintains historical account activity for online scoring.

    Historical interval:
        [current_step - window, current_step)

    Current-step transactions are not included in their
    own velocity features.
    """

    def __init__(self):
        self.histories = {
            "orig": defaultdict(deque),
            "dest": defaultdict(deque),
        }

        self.current_step = None
        self.pending_transactions = []

    def _expire_history(self, step: int):
        max_window = max(WINDOWS)

        for account_type in ("orig", "dest"):
            histories = self.histories[account_type]

            for account in list(histories):
                history = histories[account]

                while history and history[0][0] < step - max_window:
                    history.popleft()

                if not history:
                    del histories[account]

    def get_features(self, transaction: dict) -> dict:
        step = transaction["step"]

        if self.current_step is not None and step < self.current_step:
            raise ValueError(
                "Transactions must arrive in chronological step order."
            )

        if self.current_step is not None and step > self.current_step:
            self.flush_current_step()

        self.current_step = step

        self._expire_history(step)

        features = {}

        accounts = {
            "dest": transaction["nameDest"],
            "orig": transaction["nameOrig"],
        }

        for prefix, account in accounts.items():
            history = self.histories[prefix].get(account, deque())

            for window in WINDOWS:
                eligible = [
                    amount
                    for previous_step, amount in history
                    if step - window <= previous_step < step
                ]

                features[f"{prefix}_txn_count_{window}"] = len(eligible)
                features[f"{prefix}_amount_sum_{window}"] = sum(eligible)

        self.pending_transactions.append(transaction.copy())

        return {
            feature: float(features[feature])
            for feature in VELOCITY_FEATURES
        }

    def flush_current_step(self):
        """
        Commit all transactions from the current step to history.

        Call this only after all transactions at the step
        have been scored.
        """

        for transaction in self.pending_transactions:
            step = transaction["step"]
            amount = transaction["amount"]

            self.histories["orig"][transaction["nameOrig"]].append(
                (step, amount)
            )

            self.histories["dest"][transaction["nameDest"]].append(
                (step, amount)
            )

        self.pending_transactions.clear()
