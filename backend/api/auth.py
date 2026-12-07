from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, Field

from backend.auth import (
    authentication_is_configured,
    create_session_token,
    request_user,
    verify_password,
)
from backend.config import settings


router = APIRouter(prefix="/auth", tags=["Kimlik Doğrulama"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=512)


def _user_response() -> dict:
    return {
        "username": settings.erpilot_auth_username,
        "display_name": "ERPilot Yöneticisi",
        "role": "ERP Yöneticisi",
    }


@router.get("/session")
def session_status(request: Request) -> dict:
    session = request_user(request)
    return {
        "authenticated": bool(session),
        "configured": authentication_is_configured(),
        "user": _user_response() if session else None,
    }


@router.post("/login")
def login(payload: LoginRequest, response: Response) -> dict:
    if not authentication_is_configured():
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "success": False,
            "detail": (
                "Giriş henüz yapılandırılmadı. "
                "Önce python scripts/setup_login.py komutunu çalıştırın."
            ),
        }

    username_matches = payload.username.strip().lower() == (
        settings.erpilot_auth_username.strip().lower()
    )
    password_matches = verify_password(
        payload.password,
        settings.erpilot_auth_password_hash,
    )
    if not (username_matches and password_matches):
        response.status_code = status.HTTP_401_UNAUTHORIZED
        return {
            "success": False,
            "detail": "E-posta adresi veya parola hatalı.",
        }

    response.set_cookie(
        key=settings.erpilot_auth_cookie_name,
        value=create_session_token(settings.erpilot_auth_username),
        max_age=max(settings.erpilot_session_hours, 1) * 3600,
        httponly=True,
        secure=settings.erpilot_auth_cookie_secure,
        samesite="lax",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return {"success": True, "user": _user_response()}


@router.post("/logout")
def logout(response: Response) -> dict:
    response.delete_cookie(
        key=settings.erpilot_auth_cookie_name,
        path="/",
        secure=settings.erpilot_auth_cookie_secure,
        httponly=True,
        samesite="lax",
    )
    response.headers["Cache-Control"] = "no-store"
    return {"success": True}
