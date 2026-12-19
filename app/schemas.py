
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


TransactionType = Literal[
    "CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER",
]


class TransactionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transaction_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
    )
    step: int = Field(ge=0)
    type: TransactionType
    amount: float = Field(ge=0)
    nameOrig: str = Field(min_length=1)
    oldbalanceOrg: float = Field(ge=0)
    nameDest: str = Field(min_length=1)
    oldbalanceDest: float = Field(ge=0)


class TransactionResponse(BaseModel):
    score: float = Field(ge=0, le=1)
    decision: Literal["allow", "flag"]
    reasons: list[str]
    model_version: str
    latency_ms: float = Field(ge=0)
    degraded: bool = False


class BatchTransactionRequest(BaseModel):
    transactions: list[TransactionRequest] = Field(
        min_length=1,
        max_length=500,
    )


class BatchTransactionResult(BaseModel):
    index: int
    transaction_id: str | None = None
    score: float | None = Field(default=None, ge=0, le=1)
    decision: Literal["allow", "flag"] | None = None
    reasons: list[str] = Field(default_factory=list)
    model_version: str | None = None
    latency_ms: float = Field(ge=0)
    degraded: bool = False
    error: str | None = None


class BatchTransactionResponse(BaseModel):
    results: list[BatchTransactionResult]
    degraded_count: int
    latency_ms: float = Field(ge=0)
