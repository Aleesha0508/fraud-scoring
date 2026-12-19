
import threading
import time
from dataclasses import dataclass

import redis
from redis.exceptions import RedisError

from src.features import VELOCITY_FEATURES


WINDOWS = (1, 6, 24)
CIRCUIT_BREAKER_SECONDS = 5.0


# One atomic Redis operation:
# 1. Read eligible origin and destination history.
# 2. Calculate all velocity features.
# 3. Record the current transaction.
# 4. Trim old history and refresh TTLs.
VELOCITY_LUA = r"""
local step = tonumber(ARGV[1])
local member = ARGV[2]
local ttl = tonumber(ARGV[3])
local window_count = tonumber(ARGV[4])

local windows = {}
local max_window = 0

for i = 1, window_count do
    local window = tonumber(ARGV[4 + i])
    windows[i] = window
    if window > max_window then
        max_window = window
    end
end

local function calculate(key)
    local results = {}

    -- Read only the maximum required history.
    -- Lower bound is inclusive; current step is excluded.
    local entries = redis.call(
        "ZRANGEBYSCORE",
        key,
        step - max_window,
        "(" .. tostring(step),
        "WITHSCORES"
    )

    for i = 1, window_count do
        results[i] = {0, 0.0}
    end

    for i = 1, #entries, 2 do
        local entry = entries[i]
        local previous_step = tonumber(entries[i + 1])
        local separator = string.find(entry, "|", 1, true)

        if separator then
            local amount = tonumber(string.sub(entry, separator + 1))
            local age = step - previous_step

            if amount then
                for i = 1, window_count do
                    if age <= windows[i] then
                        results[i][1] = results[i][1] + 1
                        results[i][2] = results[i][2] + amount
                    end
                end
            end
        end
    end

    return results
end

-- Read both histories before writing the current transaction.
local orig_results = calculate(KEYS[1])
local dest_results = calculate(KEYS[2])

-- Write the transaction immediately.
redis.call("ZADD", KEYS[1], step, member)
redis.call("ZADD", KEYS[2], step, member)

-- Retain the inclusive lower boundary.
local cutoff = step - max_window
redis.call("ZREMRANGEBYSCORE", KEYS[1], "-inf", "(" .. tostring(cutoff))
redis.call("ZREMRANGEBYSCORE", KEYS[2], "-inf", "(" .. tostring(cutoff))

-- Safety-net expiration.
redis.call("EXPIRE", KEYS[1], ttl)
redis.call("EXPIRE", KEYS[2], ttl)

-- Return destination first, then origin, matching VELOCITY_FEATURES.
local output = {}

for i = 1, window_count do
    table.insert(output, tostring(dest_results[i][1]))
    table.insert(output, string.format("%.17g", dest_results[i][2]))
end

for i = 1, window_count do
    table.insert(output, tostring(orig_results[i][1]))
    table.insert(output, string.format("%.17g", orig_results[i][2]))
end

return output
"""


@dataclass
class VelocityResult:
    features: dict[str, float]
    degraded: bool


class RedisVelocityStore:
    def __init__(
        self,
        redis_url: str,
        ttl_seconds: int = 604800,
        connect_timeout: float = 0.1,
        socket_timeout: float = 0.1,
        key_prefix: str = "vel",
    ):
        if ttl_seconds <= 0:
            raise ValueError("Redis TTL must be positive.")

        if tuple(sorted(WINDOWS)) != WINDOWS:
            raise ValueError("Velocity windows must be sorted.")

        if not key_prefix or not key_prefix.strip():
            raise ValueError("Redis key prefix cannot be empty.")

        expected = [
            f"{prefix}_{kind}_{window}"
            for prefix in ("dest", "orig")
            for window in WINDOWS
            for kind in ("txn_count", "amount_sum")
        ]

        if set(expected) != set(VELOCITY_FEATURES):
            raise ValueError(
                "Redis velocity feature names do not match src.features."
            )

        self.ttl_seconds = ttl_seconds
        self.key_prefix = key_prefix.strip().rstrip(":")

        self.client = redis.Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=connect_timeout,
            socket_timeout=socket_timeout,
        )

        self._circuit_open_until = 0.0
        self._circuit_lock = threading.Lock()

    @staticmethod
    def _zero_features() -> dict[str, float]:
        return {name: 0.0 for name in VELOCITY_FEATURES}

    def _is_circuit_open(self) -> bool:
        with self._circuit_lock:
            return time.monotonic() < self._circuit_open_until

    def _open_circuit(self):
        with self._circuit_lock:
            self._circuit_open_until = (
                time.monotonic() + CIRCUIT_BREAKER_SECONDS
            )

    def get_features(self, transaction: dict) -> VelocityResult:
        """
        Calculate velocity features and record the current transaction.

        Historical interval for each window:
            [current_step - window, current_step)

        Redis failures return zero features and degraded=True.
        """
        if self._is_circuit_open():
            return VelocityResult(
                features=self._zero_features(),
                degraded=True,
            )

        try:
            step = int(transaction["step"])
            amount = float(transaction["amount"])

            transaction_id = transaction["transaction_id"]
            member = f"{transaction_id}|{repr(amount)}"

            keys = [
                f"{self.key_prefix}:orig:{transaction['nameOrig']}",
                f"{self.key_prefix}:dest:{transaction['nameDest']}",
            ]

            args = [
                step,
                member,
                self.ttl_seconds,
                len(WINDOWS),
                *WINDOWS,
            ]

            raw_results = self.client.eval(
                VELOCITY_LUA,
                len(keys),
                *keys,
                *args,
            )

            features = {}

            for i, feature_name in enumerate(VELOCITY_FEATURES):
                features[feature_name] = float(raw_results[i])

            return VelocityResult(features=features, degraded=False)

        except RedisError:
            self._open_circuit()

            return VelocityResult(
                features=self._zero_features(),
                degraded=True,
            )

    def close(self):
        self.client.close()
