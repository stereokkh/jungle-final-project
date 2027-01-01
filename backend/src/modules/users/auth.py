import hashlib
import hmac
import secrets
from datetime import datetime
from threading import BoundedSemaphore
from typing import Annotated

import psycopg
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from src.db import connect
from src.errors import ApiError

bearer = HTTPBearer(auto_error=False)  # 오류는 우리 형식(I9)으로 보내요


class User(BaseModel):
    id: int
    account: str
    name: str
    is_admin: bool


class LoginResult(BaseModel):
    token: str
    expires_at: datetime
    user: User


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# 한 번에 16MB를 써요. 동시에 두 개까지만 계산해서 서버 메모리를 지켜요.
hashing = BoundedSemaphore(2)


def scrypt(password: str, salt: bytes) -> bytes:
    with hashing:
        return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{scrypt(password, salt).hex()}"


def check_password(password: str, stored: str) -> bool:
    salt, expected = (bytes.fromhex(part) for part in stored.split(":"))
    return hmac.compare_digest(scrypt(password, salt), expected)


def new_token(conn: psycopg.Connection, user: dict) -> LoginResult:
    if user["suspended_at"]:
        message = "이용이 정지된 계정입니다. 운영자에게 문의해 주세요."
        raise ApiError(403, "suspended", message, user["suspended_reason"])
    token = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM tokens WHERE expires_at <= now()")
    row = conn.execute(
        """INSERT INTO tokens (token_hash, user_id, expires_at)
           VALUES (%s, %s, now() + interval '7 days') RETURNING expires_at""",
        [hash_token(token), user["id"]],
    ).fetchone()
    return LoginResult(token=token, expires_at=row["expires_at"], user=User(**user))


Sent = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


def current_user(sent: Sent) -> User:
    row = None
    if sent:
        with connect() as conn:
            row = conn.execute(
                """SELECT u.* FROM tokens t JOIN users u ON u.id = t.user_id
                   WHERE t.token_hash = %s AND t.expires_at > now()
                     AND u.suspended_at IS NULL""",
                [hash_token(sent.credentials)],
            ).fetchone()
    if row is None:
        raise ApiError(401, "login_required", "로그인이 필요합니다.")
    return User(**row)


# API 함수에 `user: CurrentUser`를 적으면 로그인한 사람만 쓸 수 있어요.
CurrentUser = Annotated[User, Depends(current_user)]


def require_admin(user: CurrentUser) -> None:
    if not user.is_admin:
        raise ApiError(403, "forbidden", "관리자만 볼 수 있습니다.")
