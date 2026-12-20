
import hashlib
import os

import pytest
import redis

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

from app.config import settings
from app.database import Base, get_db
from app.models import APIKey, Client
import app.main as main_module


TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql://localhost:5432/fraud_scoring_test",
)
TEST_REDIS_URL = os.getenv(
    "TEST_REDIS_URL",
    "redis://localhost:6379/15",
)
TEST_REDIS_PREFIX = "test_vel"

TEST_API_KEY = "test-client-api-key"
TEST_API_KEY_HASH = hashlib.sha256(
    TEST_API_KEY.encode("utf-8")
).hexdigest()

test_engine = create_engine(
    TEST_DATABASE_URL,
    pool_pre_ping=True,
)

TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=test_engine,
)


def clear_test_redis():
    client = redis.Redis.from_url(
        TEST_REDIS_URL,
        decode_responses=True,
    )
    try:
        keys = list(
            client.scan_iter(match=f"{TEST_REDIS_PREFIX}:*")
        )
        if keys:
            client.delete(*keys)
    finally:
        client.close()


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()

    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture(scope="function")
def client(db_session, monkeypatch):
    # Keep application startup seeding inside the test database.
    monkeypatch.setattr(
        main_module,
        "SessionLocal",
        TestingSessionLocal,
    )

    monkeypatch.setattr(settings, "redis_url", TEST_REDIS_URL)
    monkeypatch.setattr(
        settings,
        "redis_key_prefix",
        TEST_REDIS_PREFIX,
    )

    # Create one test client and its hashed API key.
    test_client_record = Client(name="Test Client")
    db_session.add(test_client_record)
    db_session.flush()

    db_session.add(
        APIKey(
            client_id=test_client_record.id,
            key_hash=TEST_API_KEY_HASH,
            active=True,
        )
    )
    db_session.commit()

    clear_test_redis()

    def override_get_db():
        yield db_session

    main_module.app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(main_module.app) as test_client:
            yield test_client
    finally:
        main_module.app.dependency_overrides.clear()
        clear_test_redis()
