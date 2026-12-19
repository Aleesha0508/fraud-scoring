
from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/api/health")
def health_check(request: Request):
    redis_status = "up"

    try:
        request.app.state.redis_velocity_store.client.ping()
    except Exception:
        redis_status = "down"

    return {
        "status": "ok",
        "model_loaded": request.app.state.model is not None,
        "model_features": len(request.app.state.features),
        "model_name": request.app.state.metadata["model_name"],
        "redis": redis_status,
    }
