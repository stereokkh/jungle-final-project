"""자막 검수. 관리자가 필요 없는 줄을 지우고 틀린 글을 고쳐요.

AI가 처음 만든 자막은 original에 그대로 남겨요. 그래서 지운 줄을 되살릴 수 있고,
AI가 자주 틀리는 것도 나중에 셀 수 있어요.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, field_validator

from src.db import connect
from src.errors import ApiError
from src.modules.sound.captions import BRACKETS, Captions
from src.modules.users.auth import require_admin

REVIEWED = "AI가 만들고 사람이 검수한 자막"
MARKS = "[]♬ "


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    tags=["sound"], dependencies=[Depends(require_admin), Depends(no_store)]
)


class Edit(BaseModel):
    id: int
    text: Annotated[str, Field(max_length=200)] | None  # null이면 줄을 지워요

    @field_validator("text")
    @classmethod
    def clean(cls, text: str | None) -> str | None:
        if text is None:
            return None
        text = " ".join(text.split())
        if not text.strip(MARKS):
            raise ValueError("글이 비었어요. 줄을 지우려면 null을 보내요")
        return text


class Changes(BaseModel):
    version: int  # 고치기 시작할 때 받은 version. 그사이 바뀌었으면 409예요
    edits: list[Edit]
    reviewed: bool


def change(original: list[dict], now: list[dict], edits: list[Edit], version: int):
    """고친 뒤의 줄들. AI가 만든 줄에서 다시 만들어서 지운 줄도 되살릴 수 있어요."""
    wanted = {edit.id: edit.text for edit in edits}
    if wanted.keys() - {cue["id"] for cue in original}:
        raise ApiError(422, "invalid_request", "없는 줄입니다.")
    current = {cue["id"]: cue for cue in now}
    cues = []
    for cue in original:
        kept = current.get(cue["id"])
        if cue["id"] not in wanted:
            cues += [kept] if kept else []
            continue
        text = wanted[cue["id"]]
        if text is None:
            continue
        if cue["cueType"] in BRACKETS and text != cue["text"]:
            text = f"{BRACKETS[cue['cueType']]}{text.strip(MARKS)}]"
        if kept and kept["text"] == text:
            cues.append(kept)
            continue
        new = cue | {"text": text}
        new["version"] = (kept["version"] if kept else version) + 1
        if text != cue["text"]:
            for key in ("words", "beats", "swell", "spans", "force"):
                new.pop(key, None)  # 옛 시각과 움직임은 새 글에 맞지 않아요
        cues.append(new)
    return cues


def find(conn, track_id: int, lock: str = "") -> dict:
    row = conn.execute(
        f"""SELECT t.*, v.title, v.playback_url FROM caption_tracks t
            JOIN videos v USING (video_id) WHERE t.id = %s {lock}""",
        [track_id],
    ).fetchone()
    if row is None:
        raise ApiError(404, "captions_not_found", "자막이 없습니다.")
    return row


def show(row: dict) -> dict:
    texts = {cue["id"]: cue["text"] for cue in row["body"]["cues"]}
    keys = ("id", "startMs", "endMs", "cueType", "speaker")
    return {
        "trackId": row["id"],
        "videoId": row["video_id"],
        "title": row["title"],
        "playbackUrl": row["playback_url"],
        "version": row["version"],
        "reviewed": row["reviewed"],
        # text가 null이면 지운 줄이에요. aiText는 AI가 처음 쓴 글이에요.
        # unsure는 AI가 약하게 들어서 사람이 확인할 줄이에요.
        "cues": [
            {key: cue[key] for key in keys}
            | {"aiText": cue["text"], "text": texts.get(cue["id"])}
            | {"unsure": cue.get("unsure", False)}
            for cue in (row["original"] or row["body"])["cues"]
        ],
    }


@router.get("/admin/captions")
def list_tracks(
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict:
    """시청자에게 보내는 자막들. 검수하지 않은 것이 먼저 나와요."""
    with connect() as conn:
        rows = conn.execute(
            """SELECT t.id AS "trackId", t.video_id AS "videoId", v.title, t.reviewed,
                      jsonb_array_length(t.body->'cues') AS lines
               FROM caption_tracks t JOIN videos v USING (video_id) WHERE t.is_public
               ORDER BY t.reviewed, t.created_at DESC, t.id DESC LIMIT %s OFFSET %s""",
            [size + 1, (page - 1) * size],
        ).fetchall()
    return {"items": rows[:size], "next_page": page + 1 if len(rows) > size else None}


@router.get("/admin/captions/{track_id}")
def get_track(track_id: int) -> dict:
    with connect() as conn:
        return show(find(conn, track_id))


@router.put("/admin/captions/{track_id}")
def save_track(track_id: int, changes: Changes) -> dict:
    """바꾼 줄만 받아요. 보내지 않은 줄은 그대로예요."""
    with connect() as conn:
        row = find(conn, track_id, "FOR UPDATE OF t")
        if row["version"] != changes.version:
            raise ApiError(409, "conflict", "그사이 다른 곳에서 자막을 고쳤습니다.")
        body, original = row["body"], row["original"] or row["body"]
        cues = change(original["cues"], body["cues"], changes.edits, row["version"])
        if cues != body["cues"] or changes.reviewed != row["reviewed"]:
            credit = REVIEWED if changes.reviewed else original["credit"]
            body = body | {"cues": cues, "credit": credit}
            Captions.model_validate(body)
            conn.execute(
                """UPDATE caption_tracks SET body = %s, original = %s, reviewed = %s,
                   version = version + 1 WHERE id = %s""",
                [Jsonb(body), Jsonb(original), changes.reviewed, track_id],
            )
            row = find(conn, track_id)
    return show(row)
