from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/api/health")
def health_check(request: Request):
    return {
        "status": "ok",
        "model_loaded": request.app.state.model is not None,
        "model_features": len(request.app.state.features),
        "model_name": request.app.state.metadata["model_name"],
    }