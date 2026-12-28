import hashlib
from typing import Annotated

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


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(
    sent: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    row = None
    if sent:
        with connect() as conn:
            row = conn.execute(
                """SELECT u.* FROM tokens t JOIN users u ON u.id = t.user_id
                   WHERE t.token_hash = %s AND t.expires_at > now()""",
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
