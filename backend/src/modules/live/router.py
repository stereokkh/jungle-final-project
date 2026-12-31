"""라이브 방송 목록과 채팅, 후원."""

import asyncio
import json
from contextlib import suppress
from datetime import datetime
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, StringConstraints

from src.config import settings
from src.db import connect
from src.errors import ApiError
from src.modules.community.reactions import no_store
from src.modules.live import rooms, thumbnail
from src.modules.live.detection import Detection
from src.modules.live.words import has_blocked_word
from src.modules.users.auth import CurrentUser, User

router = APIRouter(tags=["live"])
RECENT = 50  # 들어왔을 때 보내는 지난 채팅 수
TRY_AGAIN = 1013  # WebSocket에서 "잠시 뒤에 다시 연결"이라는 번호


class Channel(BaseModel):
    id: int  # 이름은 겹칠 수 있어서, 어느 채널인지는 번호로 가려요.
    name: str


class Live(BaseModel):
    live_id: str
    title: str
    description: str
    channel: Channel
    category: str
    started_at: datetime
    viewer_count: int  # 채팅에 연결된 수
    playback_url: str
    thumbnail_url: str | None  # 아직 못 찍었으면 비어 있어요


class LiveList(BaseModel):
    items: list[Live]


class NewChat(BaseModel):
    # PostgreSQL은 글자 속의 \0을 받지 않아요.
    text: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\x00]+$"
        ),
    ]


class NewDonation(BaseModel):
    amount: Annotated[int, Field(ge=1000, le=100_000)]
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^[^\x00]*$"),
    ]


class Chat(BaseModel):
    id: int
    name: str
    text: str
    amount: int | None  # 후원이면 금액(원)
    created_at: datetime


# 라이브 서버가 2분 동안 소식이 없으면 끝난 것으로 봐요.
# 직접 넣은 방송은 last_seen_at이 없어서 그대로 보여요.
GONE = "coalesce(l.last_seen_at < now() - interval '2 minutes', false)"
RUNNING = f"""SELECT l.*, c.name AS channel_name
              FROM lives l JOIN channels c ON c.id = l.channel_id
              WHERE l.ended_at IS NULL AND NOT {GONE}"""
# 시청자에게는 재생할 수 있게 된 방송만 보여요.
LIVES = f"{RUNNING} AND l.shown_at IS NOT NULL"


def to_live(row: dict) -> Live:
    live_id = row["live_id"]
    return Live(
        **row,
        channel=Channel(id=row["channel_id"], name=row["channel_name"]),
        viewer_count=rooms.viewers(live_id),
        playback_url=f"{settings.media_url}/hls/live/{live_id}/index.m3u8",
        thumbnail_url=thumbnail.url_of(live_id),
    )


def find_live(conn: psycopg.Connection, live_id: str) -> dict:
    # \0이 든 주소는 DB가 받지 않아요. 없는 방송과 같게 답해요.
    row = None
    if "\0" not in live_id:
        row = conn.execute(f"{LIVES} AND l.live_id = %s", [live_id]).fetchone()
    if row is None:
        raise ApiError(404, "live_not_found", "없거나 끝난 방송입니다.")
    return row


def get_running(conn: psycopg.Connection, channel_id: int) -> dict | None:
    """이 채널이 송출 키로 하고 있는 방송. 아직 시청자에게 안 보이는 것도 줘요."""
    return conn.execute(
        f"{RUNNING} AND l.channel_id = %s AND l.last_seen_at IS NOT NULL", [channel_id]
    ).fetchone()


def check_live(live_id: str) -> None:
    with connect() as conn:
        find_live(conn, live_id)


@router.get("/lives", dependencies=[Depends(no_store)])
def list_lives() -> LiveList:
    with connect() as conn:
        rows = conn.execute(f"{LIVES} ORDER BY l.started_at DESC, l.live_id").fetchall()
    return LiveList(items=[to_live(row) for row in rows])


@router.get("/lives/{live_id}", dependencies=[Depends(no_store)])
def get_live(live_id: str) -> Live:
    with connect() as conn:
        return to_live(find_live(conn, live_id))


class LiveDetection(BaseModel):
    detection: Detection | None


@router.get("/lives/{live_id}/detection", dependencies=[Depends(no_store)])
def get_detection(live_id: str) -> LiveDetection:
    """해설 프로그램이 방송 중에 여러 번 물어요. 비밀이 아니라 로그인은 없어요."""
    with connect() as conn:
        row = conn.execute(
            "SELECT detection FROM live_settings WHERE channel_id = %s",
            [find_live(conn, live_id)["channel_id"]],
        ).fetchone()
    return LiveDetection(detection=row and row["detection"])


def save(live_id: str, user: User, text: str, amount: int | None = None) -> Chat:
    with connect() as conn:
        find_live(conn, live_id)
        row = conn.execute(
            """INSERT INTO live_chats (live_id, user_id, text, amount)
               VALUES (%s, %s, %s, %s) RETURNING id, text, amount, created_at""",
            [live_id, user.id, text, amount],
        ).fetchone()
    return Chat(name=user.name, **row)


def read_recent(live_id: str) -> list[Chat]:
    with connect() as conn:
        find_live(conn, live_id)
        rows = conn.execute(
            """SELECT c.id, u.name, c.text, c.amount, c.created_at
               FROM live_chats c JOIN users u ON u.id = c.user_id
               WHERE c.live_id = %s ORDER BY c.id DESC LIMIT %s""",
            [live_id, RECENT],
        ).fetchall()
    return [Chat(**row) for row in reversed(rows)]


async def send(live_id: str, user: User, text: str, amount: int | None = None) -> Chat:
    if has_blocked_word(text):
        raise ApiError(400, "blocked_word", "쓸 수 없는 말이 들어 있습니다.")
    chat = await run_in_threadpool(save, live_id, user, text, amount)
    rooms.send(live_id, chat.id, message("chat", item=chat.model_dump(mode="json")))
    return chat


@router.post("/lives/{live_id}/chats", dependencies=[Depends(no_store)])
async def send_chat(live_id: str, body: NewChat, user: CurrentUser) -> Chat:
    return await send(live_id, user, body.text)


@router.post("/lives/{live_id}/donations", dependencies=[Depends(no_store)])
async def donate(live_id: str, body: NewDonation, user: CurrentUser) -> Chat:
    """시연용 후원. 실제 결제는 없어요."""
    return await send(live_id, user, body.text, body.amount)


def message(kind: str, **values) -> str:
    return json.dumps({"type": kind, **values}, ensure_ascii=False)


async def pump(socket: WebSocket, live_id: str, queue: asyncio.Queue) -> None:
    # 방에 먼저 들어간 뒤에 지난 채팅을 읽어요. 그 사이에 온 채팅도 빠지지 않아요.
    recent = await run_in_threadpool(read_recent, live_id)
    sent = {chat.id for chat in recent}
    items = [chat.model_dump(mode="json") for chat in recent]
    with suppress(WebSocketDisconnect):
        await socket.send_text(message("recent", items=items))
        while found := await queue.get():
            chat_id, text = found
            if chat_id not in sent:
                await socket.send_text(text)
        await socket.close(TRY_AGAIN)


@router.websocket("/lives/{live_id}/chat")
async def watch_chat(socket: WebSocket, live_id: str) -> None:
    """새 채팅을 받기만 해요. 보내기는 POST /lives/{live_id}/chats로 해요."""
    try:
        await run_in_threadpool(check_live, live_id)
    except ApiError:
        await socket.close()  # 받기 전에 닫으면 403이 가요
        return
    await socket.accept()
    queue = rooms.join(live_id)
    # 화면은 아무것도 보내지 않아요. 무엇이든 오면(끊김 포함) 끝내요.
    tasks = [
        asyncio.create_task(pump(socket, live_id, queue)),
        asyncio.create_task(socket.receive()),
    ]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        rooms.leave(live_id, queue)
        for task in tasks:
            task.cancel()
