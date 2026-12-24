import hmac
import secrets
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from src.config import settings
from src.db import connect
from src.errors import ApiError
from src.modules.users.auth import User, hash_token

router = APIRouter(tags=["users"])


class LoginRequest(BaseModel):
    account: Annotated[str, Field(pattern=r"^[a-z0-9]{1,20}$")]
    password: str = ""  # 관리자만 보내요


class LoginResult(BaseModel):
    token: str
    expires_at: datetime
    user: User


def can_login(user: dict | None, password: str) -> bool:
    if user is None:
        return False
    if not user["is_admin"]:
        return True
    # 서버에 비밀번호를 넣지 않았으면 관리자 로그인을 아예 막아요.
    expected = settings.admin_password
    return bool(expected) and hmac.compare_digest(password.encode(), expected.encode())


@router.post("/login")
def login(body: LoginRequest, response: Response) -> LoginResult:
    token = secrets.token_urlsafe(32)
    with connect() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE account = %s", [body.account]
        ).fetchone()
        if not can_login(user, body.password):
            raise ApiError(401, "login_required", "계정이나 비밀번호가 틀렸습니다.")
        conn.execute("DELETE FROM tokens WHERE expires_at <= now()")
        row = conn.execute(
            """INSERT INTO tokens (token_hash, user_id, expires_at)
               VALUES (%s, %s, now() + interval '7 days') RETURNING expires_at""",
            [hash_token(token), user["id"]],
        ).fetchone()
    response.headers["Cache-Control"] = "no-store"
    return LoginResult(token=token, expires_at=row["expires_at"], user=User(**user))
