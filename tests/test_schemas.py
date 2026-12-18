import pytest
from pydantic import ValidationError

from app.schemas import TransactionRequest


def valid_transaction():
    return {
        "step": 300,
        "type": "PAYMENT",
        "amount": 1000,
        "nameOrig": "C123456789",
        "oldbalanceOrg": 50000,
        "nameDest": "M987654321",
        "oldbalanceDest": 10000,
    }


def test_valid_transaction():
    transaction = TransactionRequest(**valid_transaction())

    assert transaction.type == "PAYMENT"
    assert transaction.amount == 1000


def test_negative_amount_rejected():
    data = valid_transaction()
    data["amount"] = -100

    with pytest.raises(ValidationError):
        TransactionRequest(**data)


def test_invalid_transaction_type_rejected():
    data = valid_transaction()
    data["type"] = "INVALID"

    with pytest.raises(ValidationError):
        TransactionRequest(**data)


def test_extra_field_rejected():
    data = valid_transaction()
    data["isFraud"] = 1

    with pytest.raises(ValidationError):
        TransactionRequest(**data)


def test_negative_balance_rejected():
    data = valid_transaction()
    data["oldbalanceOrg"] = -500

    with pytest.raises(ValidationError):
        TransactionRequest(**data)