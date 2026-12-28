"""카카오, 네이버, Google 계정으로 로그인해요. 순서는 docs/interfaces/login.md에 있어요.

토큰은 주소에 넣지 않아요. 회사에서 돌아오면 이 브라우저만 가진 쿠키로 확인하고,
화면이 POST /login/finish를 불러서 토큰을 받아요.
"""

import hmac
import json
import logging
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Literal
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from fastapi import APIRouter, Cookie, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from src.config import settings
from src.db import connect
from src.errors import ApiError
from src.modules.users.auth import LoginResult, hash_token, new_token

router = APIRouter(prefix="/login", tags=["users"])
logger = logging.getLogger("uvicorn.error")

Name = Literal["kakao", "naver", "google"]
Term = Literal["age", "service", "privacy", "news"]
REQUIRED = {"age", "service", "privacy"}
# 화면을 천천히 읽는 사람도 마칠 수 있게 넉넉히 둬요.
WAIT_SECONDS = 3600


@dataclass
class Company:
    authorize: str
    token: str
    me: str
    scope: str | None
    read: Callable[[dict], tuple]  # 회사가 준 정보에서 계정 번호와 이름을 꺼내요


COMPANIES: dict[str, Company] = {
    "kakao": Company(
        "https://kauth.kakao.com/oauth/authorize",
        "https://kauth.kakao.com/oauth/token",
        "https://kapi.kakao.com/v2/user/me",
        "profile_nickname",
        lambda me: (
            me["id"],
            me.get("kakao_account", {}).get("profile", {}).get("nickname"),
        ),
    ),
    "naver": Company(
        "https://nid.naver.com/oauth2.0/authorize",
        "https://nid.naver.com/oauth2.0/token",
        "https://openapi.naver.com/v1/nid/me",
        None,  # 받을 정보는 네이버 개발자 센터에서 골라요
        lambda me: (me["response"]["id"], me["response"].get("nickname")),
    ),
    "google": Company(
        "https://accounts.google.com/o/oauth2/v2/auth",
        "https://oauth2.googleapis.com/token",
        "https://openidconnect.googleapis.com/v1/userinfo",
        "openid profile",
        lambda me: (me["sub"], me.get("name")),
    ),
}


class Companies(BaseModel):
    companies: list[Name]


class Finish(BaseModel):
    agreed: list[Term] = []


def call(url: str, form: dict | None = None, token: str = "") -> dict:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    body = urlencode(form).encode() if form else None
    with urlopen(Request(url, body, headers), timeout=10) as response:
        return json.load(response)


def callback_url(name: str) -> str:
    return f"{settings.site_url}/api/v1/login/{name}/callback"


def back(result: str) -> RedirectResponse:
    """화면으로 돌려보내요. result: done, cancelled, failed"""
    url = f"{settings.site_url}/#/login?result={result}"
    return RedirectResponse(url, 302, {"Cache-Control": "no-store"})


def put_cookie(response: Response, key: str, value: str, path: str, samesite) -> None:
    response.set_cookie(
        key, value, WAIT_SECONDS, path=path, secure=True, httponly=True,
        samesite=samesite,
    )  # fmt: skip


@router.get("")
def list_companies(response: Response) -> Companies:
    """지금 쓸 수 있는 회사. 키를 넣은 회사만 나와요."""
    response.headers["Cache-Control"] = "no-store"
    return Companies(companies=[n for n in COMPANIES if n in settings.login_keys])


@router.get("/{name}")
def start(name: Name) -> RedirectResponse:
    if name not in settings.login_keys:
        return back("failed")
    state = secrets.token_urlsafe(32)
    query = {
        "response_type": "code",
        "client_id": settings.login_keys[name].id,
        "redirect_uri": callback_url(name),
        "state": state,
    }
    if COMPANIES[name].scope:
        query["scope"] = COMPANIES[name].scope
    url = f"{COMPANIES[name].authorize}?{urlencode(query)}"
    response = RedirectResponse(url, 302, {"Cache-Control": "no-store"})
    # 다른 사이트에서 돌아올 때도 와야 해서 lax예요.
    put_cookie(response, "login_state", state, f"/api/v1/login/{name}", "lax")
    return response


@router.get("/{name}/callback")
def callback(
    name: Name,
    code: str = "",
    state: str = "",
    error: str = "",
    login_state: Annotated[str, Cookie()] = "",
) -> RedirectResponse:
    # 이 브라우저에서 시작한 로그인이 아니면 받지 않아요.
    mine = login_state and hmac.compare_digest(state.encode(), login_state.encode())
    if not mine or name not in settings.login_keys:
        return back("failed")
    if error == "access_denied":
        return back("cancelled")
    company, key = COMPANIES[name], settings.login_keys[name]
    try:
        form = {
            "grant_type": "authorization_code",
            "client_id": key.id,
            "client_secret": key.secret,
            "redirect_uri": callback_url(name),
            "code": code,
            "state": state,
        }
        # 네이버는 실패해도 200을 보내요. 그때는 access_token이 없어서 KeyError가 나요.
        token = call(company.token, form)["access_token"]
        number, nickname = company.read(call(company.me, token=token))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as problem:
        logger.warning("%s 로그인 실패: %r", name, problem)
        return back("failed")
    # PostgreSQL은 글자 속의 \0을 받지 않아요.
    nickname = (nickname or "").replace("\0", "").strip()[:50] or "이용자"
    ticket = secrets.token_urlsafe(32)
    with connect() as conn:
        conn.execute("DELETE FROM login_tickets WHERE expires_at <= now()")
        conn.execute(
            """INSERT INTO login_tickets (ticket_hash, account, name, expires_at)
               VALUES (%s, %s, %s, now() + %s * interval '1 second')""",
            [hash_token(ticket), f"{name}:{number}", nickname, WAIT_SECONDS],
        )
    response = back("done")
    response.delete_cookie("login_state", path=f"/api/v1/login/{name}")
    put_cookie(response, "login_ticket", ticket, "/api/v1/login", "strict")
    return response


@router.post("/finish")
def finish(
    body: Finish,
    response: Response,
    login_ticket: Annotated[str, Cookie()] = "",
) -> LoginResult:
    """회사에서 돌아온 뒤 불러요. 처음 온 사람은 필수 약관에 동의해야 계정이 생겨요."""
    with connect() as conn:
        ticket = conn.execute(
            """SELECT * FROM login_tickets
               WHERE ticket_hash = %s AND expires_at > now() FOR UPDATE""",
            [hash_token(login_ticket)],
        ).fetchone()
        if ticket is None:
            raise ApiError(401, "login_required", "로그인을 처음부터 다시 해 주세요.")
        user = conn.execute(
            "SELECT * FROM users WHERE account = %s", [ticket["account"]]
        ).fetchone()
        if user is None:
            if not REQUIRED <= set(body.agreed):
                message = "필수 약관에 동의해야 합니다."
                raise ApiError(409, "consent_required", message)
            # 두 창에서 동시에 가입해도 계정은 하나예요.
            user = conn.execute(
                """INSERT INTO users (account, name) VALUES (%s, %s)
                   ON CONFLICT (account) DO UPDATE SET name = excluded.name
                   RETURNING *""",
                [ticket["account"], ticket["name"]],
            ).fetchone()
            conn.execute(
                """INSERT INTO consents (user_id, term) SELECT %s, unnest(%s::text[])
                   ON CONFLICT DO NOTHING""",
                [user["id"], body.agreed],
            )
        conn.execute(
            "DELETE FROM login_tickets WHERE ticket_hash = %s", [ticket["ticket_hash"]]
        )
        result = new_token(conn, user)
    response.headers["Cache-Control"] = "no-store"
    response.delete_cookie("login_ticket", path="/api/v1/login")
    return result
