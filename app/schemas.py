from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


TransactionType = Literal[
    "CASH_IN",
    "CASH_OUT",
    "DEBIT",
    "PAYMENT",
    "TRANSFER"
]


class TransactionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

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