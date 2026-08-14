from urllib.parse import urlencode

import bcrypt
import httpx
from fastapi import Depends, Request
from fastapi.responses import RedirectResponse
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import AdminUser

COOKIE_NAME = "admin_session"

_serializer = URLSafeTimedSerializer(settings.secret_key, salt="admin-auth")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"), password_hash.encode("utf-8")
        )
    except ValueError:
        return False


def create_session_cookie(user_id: int) -> str:
    return _serializer.dumps({"uid": user_id})


def read_session(request: Request) -> int | None:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    try:
        data = _serializer.loads(token, max_age=60 * 60 * 24 * 14)
    except (BadSignature, SignatureExpired):
        return None
    return data.get("uid")


def clear_session_cookie() -> RedirectResponse:
    resp = RedirectResponse("/admin/login", status_code=303)
    resp.delete_cookie(COOKIE_NAME)
    return resp


def require_admin(
    request: Request, db: Session = Depends(get_db)
) -> AdminUser:
    uid = read_session(request)
    if uid is None:
        raise RedirectException("/admin/login")
    user = db.get(AdminUser, uid)
    if user is None:
        raise RedirectException("/admin/login")
    return user


class RedirectException(Exception):
    def __init__(self, url: str, status_code: int = 303):
        self.url = url
        self.status_code = status_code


def google_auth_url(callback_path: str = "/admin/login/google/callback") -> str:
    if not settings.google_client_id:
        return ""
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.redirect_base_url.rstrip("/") + callback_path,
        "response_type": "code",
        "scope": "openid email",
        "access_type": "online",
        "prompt": "select_account",
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)


async def google_exchange_code(
    code: str, callback_path: str = "/admin/login/google/callback"
) -> dict | None:
    token_resp = await httpx.AsyncClient().post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "redirect_uri": settings.redirect_base_url.rstrip("/") + callback_path,
            "grant_type": "authorization_code",
        },
    )
    if token_resp.status_code != 200:
        return None
    access_token = token_resp.json().get("access_token")
    if not access_token:
        return None
    userinfo_resp = await httpx.AsyncClient().get(
        "https://www.googleapis.com/oauth2/v3/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    if userinfo_resp.status_code != 200:
        return None
    info = userinfo_resp.json()
    return {"sub": info.get("sub"), "email": info.get("email", "")}
