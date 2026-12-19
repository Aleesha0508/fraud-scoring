
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.model_loader import load_model_artifacts
from app.redis_velocity import RedisVelocityStore
from app.routers import health, score
from app.velocity import VelocityTracker


@asynccontextmanager
async def lifespan(app: FastAPI):
    artifacts = load_model_artifacts()

    app.state.model = artifacts["model"]
    app.state.metadata = artifacts["metadata"]
    app.state.explainer = artifacts["explainer"]
    app.state.threshold = artifacts["threshold"]
    app.state.features = artifacts["features"]

    # Redis client creation does not require Redis to be reachable.
    app.state.redis_velocity_store = RedisVelocityStore(
        redis_url=settings.redis_url,
        ttl_seconds=settings.redis_ttl_seconds,
        key_prefix=settings.redis_key_prefix,
)
    # Retained as a reference implementation for parity tests.
    app.state.velocity_tracker = VelocityTracker()

    print("Model artifacts loaded successfully.")
    print("Redis velocity store initialized.")

    yield

    app.state.redis_velocity_store.close()
    print("Application shutting down.")


app = FastAPI(
    title="Real-Time Fraud Scoring API",
    description="API for detecting potentially fraudulent transactions.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(health.router)
app.include_router(score.router)
