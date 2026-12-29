"""라이브 방송 목록과 채팅, 별풍선(후원)."""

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
from src.modules.live import rooms
from src.modules.live.words import has_blocked_word
from src.modules.users.auth import CurrentUser, User

router = APIRouter(tags=["live"])
MAX_POINTS = 1_000_000
RECENT = 50  # 들어왔을 때 보내는 지난 채팅 수
TRY_AGAIN = 1013  # WebSocket에서 "잠시 뒤에 다시 연결"이라는 번호


class Channel(BaseModel):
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


class NewCharge(BaseModel):
    amount: Annotated[int, Field(ge=1000, le=100_000)]


class NewDonation(NewCharge):
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=200, pattern=r"^[^\x00]*$"),
    ]


class Chat(BaseModel):
    id: int
    name: str
    text: str
    amount: int | None  # 별풍선이면 쓴 포인트
    created_at: datetime


class Points(BaseModel):
    balance: int


class Donation(Points):
    chat: Chat


LIVES = """SELECT l.*, c.name AS channel_name
           FROM lives l JOIN channels c ON c.id = l.channel_id
           WHERE l.ended_at IS NULL"""


def to_live(row: dict) -> Live:
    live_id = row["live_id"]
    return Live(
        **row,
        channel=Channel(name=row["channel_name"]),
        viewer_count=rooms.viewers(live_id),
        playback_url=f"{settings.media_url}/hls/live/{live_id}/index.m3u8",
    )


def find_live(conn: psycopg.Connection, live_id: str) -> dict:
    # \0이 든 주소는 DB가 받지 않아요. 없는 방송과 같게 답해요.
    row = None
    if "\0" not in live_id:
        row = conn.execute(f"{LIVES} AND l.live_id = %s", [live_id]).fetchone()
    if row is None:
        raise ApiError(404, "live_not_found", "없거나 끝난 방송입니다.")
    return row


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


def add_chat(
    conn: psycopg.Connection, live_id: str, user: User, text: str, amount: int | None
) -> Chat:
    row = conn.execute(
        """INSERT INTO live_chats (live_id, user_id, text, amount)
           VALUES (%s, %s, %s, %s) RETURNING id, text, amount, created_at""",
        [live_id, user.id, text, amount],
    ).fetchone()
    return Chat(name=user.name, **row)


def save(live_id: str, text: str, user: User) -> Chat:
    with connect() as conn:
        find_live(conn, live_id)
        return add_chat(conn, live_id, user, text, None)


def save_donation(live_id: str, body: NewDonation, user: User) -> Donation:
    # 한 트랜잭션이라 포인트만 빠지거나 후원만 남는 일이 없어요.
    with connect() as conn:
        find_live(conn, live_id)
        # 확인과 빼기를 한 문장으로 해야 동시에 보내도 0보다 작아지지 않아요.
        row = conn.execute(
            """UPDATE users SET points = points - %(amount)s
               WHERE id = %(id)s AND points >= %(amount)s RETURNING points""",
            {"amount": body.amount, "id": user.id},
        ).fetchone()
        if row is None:
            raise ApiError(400, "not_enough_points", "포인트가 모자랍니다.")
        chat = add_chat(conn, live_id, user, body.text, body.amount)
    return Donation(chat=chat, balance=row["points"])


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


@router.post("/lives/{live_id}/chats", dependencies=[Depends(no_store)])
async def send_chat(live_id: str, body: NewChat, user: CurrentUser) -> Chat:
    check_words(body.text)
    chat = await run_in_threadpool(save, live_id, body.text, user)
    tell_room(live_id, chat)
    return chat


@router.get("/points", dependencies=[Depends(no_store)])
def get_points(user: CurrentUser) -> Points:
    with connect() as conn:
        row = conn.execute(
            "SELECT points AS balance FROM users WHERE id = %s", [user.id]
        ).fetchone()
    return Points(**row)


@router.post("/points/charges", dependencies=[Depends(no_store)])
def charge_points(body: NewCharge, user: CurrentUser) -> Points:
    """가상 충전. 실제 결제는 없어요."""
    with connect() as conn:
        row = conn.execute(
            """UPDATE users SET points = points + %(amount)s
               WHERE id = %(id)s AND points + %(amount)s <= %(max)s
               RETURNING points AS balance""",
            {"amount": body.amount, "id": user.id, "max": MAX_POINTS},
        ).fetchone()
    if row is None:
        raise ApiError(
            400, "too_many_points", f"포인트는 {MAX_POINTS:,}까지 가질 수 있습니다."
        )
    return Points(**row)


@router.post("/lives/{live_id}/donations", dependencies=[Depends(no_store)])
async def donate(live_id: str, body: NewDonation, user: CurrentUser) -> Donation:
    check_words(body.text)
    donation = await run_in_threadpool(save_donation, live_id, body, user)
    tell_room(live_id, donation.chat)
    return donation


def check_words(text: str) -> None:
    if has_blocked_word(text):
        raise ApiError(400, "blocked_word", "쓸 수 없는 말이 들어 있습니다.")


def tell_room(live_id: str, chat: Chat) -> None:
    rooms.send(live_id, chat.id, message("chat", item=chat.model_dump(mode="json")))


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
