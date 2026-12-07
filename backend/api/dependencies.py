import secrets

from fastapi import Header, HTTPException, status

from backend.config import settings


def require_operations_api_key(
    x_erpilot_key: str | None = Header(default=None),
) -> None:
    configured_key = (settings.erpilot_api_key or "").strip()
    if not configured_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "ERPILOT_API_KEY is not configured. Write endpoints are "
                "disabled until a key is set in .env."
            ),
        )
    if not x_erpilot_key or not secrets.compare_digest(
        x_erpilot_key,
        configured_key,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-ERPilot-Key header.",
        )
