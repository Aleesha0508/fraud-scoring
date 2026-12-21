
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.database import SessionLocal
from app.model_loader import load_model_artifacts
from app.models import ModelVersion
from app.redis_velocity import RedisVelocityStore
from app.routers import health, score
from app.velocity import VelocityTracker
from app.routers import admin, health, score


def seed_model_version(metadata: dict, threshold: float) -> None:
    """Create or update the active model version in the database."""

    model_name = metadata["model_name"]
    validation_metrics = metadata.get("validation_metrics", {})

    with SessionLocal() as db:
        with db.begin():
            # Deactivate any previously active model versions.
            db.query(ModelVersion).filter(
                ModelVersion.active.is_(True)
            ).update(
                {ModelVersion.active: False},
                synchronize_session=False,
            )

            # Reuse the existing record if it is already present.
            model_version = (
                db.query(ModelVersion)
                .filter(ModelVersion.name == model_name)
                .first()
            )

            if model_version is None:
                model_version = ModelVersion(name=model_name)
                db.add(model_version)

            model_version.metrics = validation_metrics
            model_version.threshold = threshold
            model_version.active = True

    print(f"Active model version seeded: {model_name}")
    print(f"Classification threshold: {threshold}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    artifacts = load_model_artifacts()

    app.state.model = artifacts["model"]
    app.state.metadata = artifacts["metadata"]
    app.state.explainer = artifacts["explainer"]
    app.state.threshold = artifacts["threshold"]
    app.state.features = artifacts["features"]

    # Seed the model version after database migrations.
    seed_model_version(
        metadata=artifacts["metadata"],
        threshold=artifacts["threshold"],
    )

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
app.include_router(admin.router)
