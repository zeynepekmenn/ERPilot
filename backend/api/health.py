from fastapi import APIRouter

from backend.config import settings

router = APIRouter(
    tags=["Health"],
)


@router.get("/api/status")
def root() -> dict:
    return {
        "message": "ERPilot API is running",
        "status": "Healthy",
        "version": settings.app_version,
    }


@router.get("/health")
def health() -> dict:
    return {
        "status": "Healthy",
    }
