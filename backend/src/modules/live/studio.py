"""송출 키와 방송 설정, 그리고 라이브 서버가 부르는 주소.

송출 키는 비밀이고 live_id는 시청 주소에 나와요.
그래서 라이브 서버가 키를 보내면 live_id를 알려 줘요.
"""

import re
import secrets
from typing import Annotated, Literal

import psycopg
from fastapi import APIRouter, Depends
from psycopg.types.json import Jsonb
from pydantic import BaseModel, StringConstraints

from src.config import settings
from src.db import connect
from src.errors import ApiError
from src.modules.community.reactions import no_store
from src.modules.live import replay, thumbnail
from src.modules.live.detection import Detection
from src.modules.live.router import GONE, Live, get_running, to_live
from src.modules.upload.router import Category, Description, Title
from src.modules.users.auth import CurrentUser, User

router = APIRouter(tags=["studio"], dependencies=[Depends(no_store)])
if settings.media_bucket and settings.database_url:
    replay.run_in_background()
    thumbnail.run_in_background()

Key = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]


class LiveSettings(BaseModel):
    title: str
    description: str
    category: str
    save_replay: bool  # 방송이 끝나면 다시보기로 남겨요
    detection: Detection | None = None  # 해설이 살필 곳. 정하지 않았으면 비어 있어요
    server_url: str  # OBS의 [서버] 칸
    stream_key: str  # OBS의 [스트림 키] 칸
    # off: 방송 전, preparing: 송출을 받았고 곧 보여요, on: 시청자에게 보여요
    state: Literal["off", "preparing", "on"]
    live: Live | None


class LiveChanges(BaseModel):
    """보낸 것만 바꿔요."""

    title: Title = None
    description: Description = None
    category: Category = None
    save_replay: bool = None
    detection: Detection | None = None  # null을 보내면 정하지 않은 것으로 돌아가요


class Publish(BaseModel):
    """MediaMTX가 보내는 것 가운데 쓰는 것만."""

    action: str
    path: str


class Start(BaseModel):
    key: Key


class Beat(BaseModel):
    key: Key
    live_id: str
    shown: bool  # 재생목록이 나왔으면 true


class End(BaseModel):
    key: Key
    live_id: str


class Started(BaseModel):
    live_id: str


def my_channel(conn: psycopg.Connection, user: User) -> int:
    """내 채널 번호. 채널과 송출 키는 처음 열 때 만들어요."""
    if user.account.startswith("demo"):
        # 체험 계정은 비밀번호가 없어서, 막지 않으면 아무나 방송할 수 있어요.
        raise ApiError(403, "forbidden", "체험 계정으로는 방송할 수 없습니다.")
    found = conn.execute(
        """SELECT channel_id FROM live_settings JOIN channels ON id = channel_id
           WHERE user_id = %s""",
        [user.id],
    ).fetchone()
    if found:
        return found["channel_id"]
    channel_id = conn.execute(
        """INSERT INTO channels (name, user_id) VALUES (%s, %s)
           ON CONFLICT (user_id) DO UPDATE SET user_id = excluded.user_id
           RETURNING id""",
        [user.name, user.id],
    ).fetchone()["id"]
    conn.execute(
        """INSERT INTO live_settings (channel_id, stream_key, title)
           VALUES (%s, %s, %s) ON CONFLICT (channel_id) DO NOTHING""",
        [channel_id, secrets.token_hex(16), f"{user.name}의 방송"],
    )
    return channel_id


def read(conn: psycopg.Connection, channel_id: int) -> LiveSettings:
    row = conn.execute(
        "SELECT * FROM live_settings WHERE channel_id = %s", [channel_id]
    ).fetchone()
    live = get_running(conn, channel_id)
    state = "off" if live is None else "on" if live["shown_at"] else "preparing"
    return LiveSettings(
        **row,
        server_url=settings.live_url,
        state=state,
        live=to_live(live) if live else None,
    )


@router.get("/studio/live")
def get_settings(user: CurrentUser) -> LiveSettings:
    with connect() as conn:
        return read(conn, my_channel(conn, user))


@router.patch("/studio/live")
def change(body: LiveChanges, user: CurrentUser) -> LiveSettings:
    """방송 중에 바꾸면 지금 방송에도 바로 적용돼요."""
    changes = body.model_dump(exclude_unset=True)
    if body.detection:
        changes["detection"] = Jsonb(body.detection.model_dump())
    with connect() as conn:
        channel_id = my_channel(conn, user)
        if changes:
            # 이름은 LiveChanges에 적은 것뿐이라 SQL에 그대로 넣어도 돼요.
            columns = ", ".join(f"{name} = %({name})s" for name in changes)
            values = changes | {"channel_id": channel_id}
            conn.execute(
                f"UPDATE live_settings SET {columns} WHERE channel_id = %(channel_id)s",
                values,
            )
            conn.execute(
                """UPDATE lives l SET title = s.title, description = s.description,
                       category = s.category
                   FROM live_settings s
                   WHERE s.channel_id = l.channel_id AND l.channel_id = %s
                     AND l.ended_at IS NULL AND l.last_seen_at IS NOT NULL""",
                [channel_id],
            )
        return read(conn, channel_id)


@router.post("/studio/live/key")
def new_key(user: CurrentUser) -> LiveSettings:
    """키를 새로 만들어요. 옛 키로 하던 방송은 사이트에서 바로 사라져요."""
    with connect() as conn:
        channel_id = my_channel(conn, user)
        conn.execute(
            "UPDATE live_settings SET stream_key = %s WHERE channel_id = %s",
            [secrets.token_hex(16), channel_id],
        )
        conn.execute(
            """UPDATE lives SET ended_at = now()
               WHERE channel_id = %s AND ended_at IS NULL
                 AND last_seen_at IS NOT NULL""",
            [channel_id],
        )
        return read(conn, channel_id)


# 아래는 라이브 서버만 불러요. 송출 키를 아는 것이 곧 자격이라 다른 비밀번호는 없어요.
def find_key(conn: psycopg.Connection, key: str) -> dict:
    """설정 줄을 잠가서, 두 서버가 같이 물어도 방송을 하나만 만들어요."""
    row = conn.execute(
        """SELECT s.* FROM live_settings s JOIN channels c ON c.id = s.channel_id
           JOIN users u ON u.id = c.user_id
           WHERE s.stream_key = %s AND u.suspended_at IS NULL FOR UPDATE OF s""",
        [key],
    ).fetchone()
    if row is None:
        raise ApiError(403, "forbidden", "없는 송출 키입니다.")
    return row


@router.post("/live-hooks/auth", status_code=204)
def check_publish(body: Publish) -> None:
    """MediaMTX가 송출을 받아도 되는지 물어요. 204면 받고, 403이면 끊어요."""
    key = re.fullmatch(r"live/([0-9a-f]{32})", body.path)
    if body.action != "publish" or not key:
        raise ApiError(403, "forbidden", "없는 송출 키입니다.")
    with connect() as conn:
        find_key(conn, key[1])


@router.post("/live-hooks/start")
def start(body: Start) -> Started:
    """송출이 시작되거나 다시 연결되면 불러요. 하던 방송이 있으면 그대로 이어요."""
    with connect() as conn:
        mine = find_key(conn, body.key)
        # 끝을 알리지 못하고 멈춘 방송은 마지막으로 본 때에 끝난 것으로 해요.
        conn.execute(
            f"""UPDATE lives l SET ended_at = last_seen_at
                WHERE channel_id = %s AND ended_at IS NULL AND {GONE}""",
            [mine["channel_id"]],
        )
        live = get_running(conn, mine["channel_id"])
        if live:
            return Started(live_id=live["live_id"])
        live_id = f"l_{secrets.token_hex(8)}"
        conn.execute(
            """INSERT INTO lives (live_id, title, description, channel_id, category,
                                  shown_at, last_seen_at)
               VALUES (%s, %s, %s, %s, %s, NULL, now())""",
            [live_id, mine["title"], mine["description"], mine["channel_id"],
             mine["category"]],
        )  # fmt: skip
        return Started(live_id=live_id)


@router.post("/live-hooks/beat", status_code=204)
def beat(body: Beat) -> None:
    """방송이 이어지고 있다고 30초마다 알려요. 2분 동안 없으면 목록에서 빠져요."""
    with connect() as conn:
        mine = find_key(conn, body.key)
        conn.execute(
            """UPDATE lives SET last_seen_at = now(),
                   shown_at = coalesce(shown_at, CASE WHEN %s THEN now() END)
               WHERE live_id = %s AND channel_id = %s AND ended_at IS NULL""",
            [body.shown, body.live_id, mine["channel_id"]],
        )


@router.post("/live-hooks/end", status_code=204)
def end(body: End) -> None:
    """방송이 끝나면 불러요. 두 서버가 모두 불러도 괜찮아요."""
    with connect() as conn:
        mine = find_key(conn, body.key)
        conn.execute(
            """UPDATE lives SET ended_at = now(),
                   replay_pending = %s AND shown_at IS NOT NULL
               WHERE live_id = %s AND channel_id = %s AND ended_at IS NULL""",
            [mine["save_replay"], body.live_id, mine["channel_id"]],
        )
