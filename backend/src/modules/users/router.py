import hmac
from typing import Annotated

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from src.config import settings
from src.db import connect
from src.errors import ApiError
from src.modules.upload.convert import delete_files
from src.modules.users.auth import (
    CurrentUser,
    LoginResult,
    Sent,
    hash_token,
    new_token,
)
from src.modules.users.social import router as social

router = APIRouter(tags=["users"])
router.include_router(social)


class LoginRequest(BaseModel):
    account: Annotated[str, Field(pattern=r"^[a-z0-9]{1,20}$")]
    password: str = ""  # 관리자만 보내요


def can_login(user: dict | None, password: str) -> bool:
    if user is None:
        return False
    if not user["is_admin"]:
        # 비밀번호 없이 들어가는 것은 체험 계정뿐이에요. 회사 계정은 안 돼요.
        return user["account"].startswith("demo")
    # 서버에 비밀번호를 넣지 않았으면 관리자 로그인을 아예 막아요.
    expected = settings.admin_password
    return bool(expected) and hmac.compare_digest(password.encode(), expected.encode())


@router.post("/login")
def login(body: LoginRequest, response: Response) -> LoginResult:
    with connect() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE account = %s", [body.account]
        ).fetchone()
        if not can_login(user, body.password):
            raise ApiError(401, "login_required", "계정이나 비밀번호가 틀렸습니다.")
        result = new_token(conn, user)
    response.headers["Cache-Control"] = "no-store"
    return result


@router.post("/logout", status_code=204)
def logout(sent: Sent) -> None:
    """이 토큰만 끝내요. 다른 기기의 로그인은 그대로예요."""
    if sent:
        with connect() as conn:
            conn.execute(
                "DELETE FROM tokens WHERE token_hash = %s",
                [hash_token(sent.credentials)],
            )


@router.delete("/me", status_code=204)
def leave(user: CurrentUser) -> None:
    """탈퇴. 계정, 시청 기록, 동의 기록, 올린 영상을 지워요. 되돌릴 수 없어요."""
    if ":" not in user.account:  # 체험 계정과 관리자는 여러 사람이 함께 써요
        raise ApiError(403, "forbidden", "함께 쓰는 계정은 탈퇴할 수 없습니다.")
    with connect() as conn:
        # 이용자 줄을 잠가서, 지우는 동안 새 영상을 올리지 못하게 해요.
        conn.execute("SELECT 1 FROM users WHERE id = %s FOR UPDATE", [user.id])
        videos = conn.execute(
            """SELECT v.video_id, v.status FROM videos v
               JOIN channels c ON c.id = v.channel_id
               WHERE c.user_id = %s FOR UPDATE OF v""",
            [user.id],
        ).fetchall()
        if any(video["status"] == "processing" for video in videos):
            # 지금 지우면 변환이 끝나면서 파일이 다시 생겨요.
            message = "변환 중인 영상이 있습니다. 변환이 끝난 뒤 탈퇴할 수 있습니다."
            raise ApiError(409, "still_converting", message)
        copying = conn.execute(
            """SELECT 1 FROM lives l JOIN channels c ON c.id = l.channel_id
               WHERE c.user_id = %s AND l.replay_pending
                 AND l.ended_at > now() - interval '1 day'""",
            [user.id],
        ).fetchone()
        if copying:
            message = "다시보기를 만들고 있습니다. 몇 분 뒤에 탈퇴할 수 있습니다."
            raise ApiError(409, "still_converting", message)
        ids = [video["video_id"] for video in videos]
        # 파일을 먼저 지워요. 실패하면 계정이 남아 있어서 다시 할 수 있어요.
        delete_files(ids)
        conn.execute("DELETE FROM videos WHERE video_id = ANY(%s)", [ids])
        # 방송 조각은 7일 뒤 저절로 지워져요. 방송하던 중이면 목록에서 바로 사라져요.
        conn.execute(
            """DELETE FROM lives USING channels c
               WHERE c.id = channel_id AND c.user_id = %s""",
            [user.id],
        )
        conn.execute("DELETE FROM channels WHERE user_id = %s", [user.id])
        conn.execute("DELETE FROM users WHERE id = %s", [user.id])
