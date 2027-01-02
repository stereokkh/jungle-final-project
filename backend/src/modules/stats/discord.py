"""디스코드 채널에 현황 메시지 하나를 띄워 두고 1분마다 고쳐요.

API가 죽어도 알 수 있게, API가 아니라 상태 기록기(infra/status/agent.py)가 불러요.

채널을 열면 맨 아래가 먼저 보여서 '전체'를 마지막에 둬요.
"""

import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from src.db import connect
from src.modules.stats import aws
from src.modules.stats.read import PLAN_BYTES, collect

GREEN, RED, GRAY = 0x2E9E4F, 0xD93636, 0x8A8F98
NOT_YET = "새 버전을 배포한 뒤부터 셉니다."
PAGE = "https://audivia.cloud/admin.html#/status"
SAVE = """INSERT INTO discord_message (message_id) VALUES (%s)
ON CONFLICT (id) DO UPDATE SET message_id = EXCLUDED.message_id"""
# 웹 화면의 이름(frontend/src/admin/format.js)과 같게 써요.
NAMES = {
    "GET /videos": "영상 목록",
    "GET /videos/{video_id}": "영상 정보",
    "GET /videos/{video_id}/description": "음성 해설",
    "GET /search": "검색",
    "POST /login": "로그인",
    "GET /history": "시청 기록 보기",
    "POST /history": "시청 위치 저장",
}


def usd(value, digits=2) -> str:
    value = float(value or 0)
    return f"{'-' if value < 0 else ''}${abs(value):,.{digits}f}"


def seconds(ms: int | None) -> str:
    return "-" if ms is None else f"{ms / 1000:g}초"


def size(count: int) -> str:
    if count >= 1e9:
        return f"{count / 1e9:.1f}GB"
    return f"{count / 1e6:,.0f}MB" if count >= 1e6 or not count else "1MB 미만"


def meter(value: int) -> str:
    full = min(8, round(value / 12.5))
    return f"{'▰' * full}{'▱' * (8 - full)} {value}%"


def wave(values: list[int]) -> str:
    """작은 막대그래프. 가장 큰 값이 가장 높은 막대예요."""
    top = max(values, default=0) or 1
    return "".join("▁▂▃▄▅▆▇█"[round(v / top * 7)] for v in values)


def rate(calls: int, hours: int) -> str:
    each = calls / (hours * 60)
    return f"1분에 {each:.0f}번" if each >= 1 or not calls else "1분에 1번 미만"


def when(at) -> str:
    return f"<t:{int(at.timestamp())}:R>"  # 디스코드가 '3분 전'처럼 바꿔서 보여 줘요


def field(name: str, *lines: str) -> dict:
    return {"name": name, "value": "\n".join(lines) or "-", "inline": True}


def machine(now: dict) -> list[dict]:
    return [
        field("CPU", meter(now["cpu"])),
        field("메모리", meter(now["memory"])),
        field("디스크", meter(now["disk"])),
        field("받는 방송", f"{now['broadcasts']}개"),
        field("보낸 양", f"1분에 {size(now['sent_bytes'])}"),
        field("서버를 켠 때", when(now["booted_at"])),
    ]


def card(title: str, stats: dict, server: str | None) -> dict:
    bad = [p for p in stats["problems"] if server in (None, p["server"])]
    text = "\n".join(f"- {p['text']}" for p in bad[:10]) or "문제가 없습니다."
    mark = "⚠️ 확인할 것" if bad else "✅"
    text = f"**{mark} {len(bad)}개**\n{text}" if bad else f"**{mark} {text}**"
    return {"title": title, "color": RED if bad else GREEN, "description": text}


def live_card(stats: dict) -> dict:
    now = stats["servers"].get("live")
    result = card("🎥 라이브 서버", stats, "live")
    if now and now["running"]:
        return {**result, "fields": machine(now)}
    result["title"] = "⚫ 라이브 서버 (꺼짐)"
    text = "**꺼져 있습니다.** 방송은 메인 서버가 받습니다."
    if now:
        text += f"\n마지막 신호 {when(now['at'])}"
    if result["color"] == RED:
        return {**result, "description": f"{result['description']}\n{text}"}
    return {**result, "color": GRAY, "description": text}


def main_card(stats: dict) -> dict:
    now = stats["servers"].get("main")
    fields = machine(now) if now else [field("상태", "아직 기록이 없습니다.")]
    if not stats["api"]["counting"]:
        fields.append({"name": "API 호출", "value": NOT_YET})
        return {**card("🖥️ 메인 서버", stats, "main"), "fields": fields}
    calls = [bar["api_calls"] for bar in stats["series"]]
    fields.append(
        {
            "name": f"API 호출 24시간 (가장 많은 1시간 {max(calls):,}번)",
            "value": f"`{wave(calls)}`",
        }
    )
    lines = []
    for r in stats["routes"][:5]:
        name = NAMES.get(r["route"], r["route"])
        errors = f" · 오류 {r['errors']:,}번" if r["errors"] else ""
        lines.append(f"**{name}** {r['calls']:,}번 · {seconds(r['p95_ms'])}{errors}")
    text = "\n".join(lines) or "호출이 없습니다."
    fields.append({"name": "많이 부른 기능 (24시간)", "value": text})
    return {**card("🖥️ 메인 서버", stats, "main"), "fields": fields}


def total_card(day: dict, hour: dict, month_ai: list[dict], usage: dict | None) -> dict:
    states = []
    for key, name in (("main", "메인"), ("live", "라이브")):
        now = day["servers"].get(key)
        states.append(f"{'🟢' if now and now['running'] else '⚫'} {name}")
    main = day["servers"].get("main")
    if main and main["running"] and main["api_ok"] is not None:
        states.append(f"{'🟢' if main['api_ok'] else '🔴'} API")
    on_air = [s["broadcasts"] for s in day["servers"].values() if s["running"]]
    api, last = day["api"], hour["api"]
    share = f" ({api['errors'] / api['calls']:.1%})" if api["calls"] else ""
    counted = [
        field(
            "응답 시간",
            f"1시간 {seconds(last['p95_ms'])}",
            f"24시간 {seconds(api['p95_ms'])}",
        ),
        field(
            "API 호출",
            f"1시간 {last['calls']:,}번",
            f"24시간 {api['calls']:,}번",
            rate(last["calls"], 1),
        ),
        field(
            "서버 오류",
            f"1시간 {last['errors']:,}번",
            f"24시간 {api['errors']:,}번{share}",
        ),
    ]
    if not api["counting"]:
        counted = [field("API 호출", NOT_YET)]
    unknown = sum(a["unknown_calls"] for a in day["ai"])
    ai = [
        f"{name} {usd(sum(a['cost_usd'] or 0 for a in rows))}"
        for name, rows in (("24시간", day["ai"]), ("30일", month_ai))
    ]
    ai.append(f"호출 {sum(a['calls'] for a in day['ai']):,}번 (24시간)")
    if unknown:
        ai.append(f"금액 모름 {unknown:,}번")
    money = traffic = ["아직 받지 못했습니다."]
    if usage:
        pay = float(usage["month_usd"]) + float(usage["credit_usd"])
        money = [
            f"이번 달 {usd(usage['month_usd'])}",
            f"크레딧 빼면 {usd(round(pay, 2))}",
        ]
        used = usage["traffic"].get("video_bytesdownloaded", 0)
        traffic = [f"이번 달 {size(used)}", f"요금제 50TB의 {used / PLAN_BYTES:.1%}"]
    return {
        **card("📊 오디비아 전체", day, None),
        "url": PAGE,
        "fields": [
            field("서버", *states),
            field("방송", f"{max(on_air, default=0)}개"),
            *counted,
            field("AI 비용", *ai),
            field("AWS 비용", *money),
            field("영상 전송량", *traffic),
            # 휴대폰에서는 '몇 초 전'이 멈춘 것처럼 보여서, 여기만 시각을 그대로 적어요.
            field("마지막 갱신", f"<t:{int(day['now'].timestamp())}:T>"),
        ],
        "footer": {
            "text": "1분마다 바뀝니다. 갱신이 3분 넘게 멈췄으면 메인 서버를 확인하세요."
        },
    }


def message() -> dict:
    usage = aws.usage()["data"]
    day, hour, month = collect(24), collect(1), collect(720)
    cards = [live_card(day), main_card(day), total_card(day, hour, month["ai"], usage)]
    return {
        "username": "오디비아 현황",
        "embeds": cards,
        "allowed_mentions": {"parse": []},
    }


def send(method: str, url: str, body: dict) -> dict:
    # 기본 이름(Python-urllib)은 디스코드가 막아요.
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "DiscordBot (status, 1.0)",
    }
    request = Request(url, json.dumps(body).encode(), headers, method=method)
    with urlopen(request, timeout=10) as reply:
        return json.load(reply)


def publish(hook: str) -> None:
    body = message()
    with connect() as conn:
        saved = conn.execute("SELECT message_id FROM discord_message").fetchone()
    if saved:
        try:
            send("PATCH", f"{hook}/messages/{saved['message_id']}", body)
            return
        except HTTPError as error:
            if error.code != 404:  # 404면 누가 지웠거나 채널을 바꿨어요. 새로 띄워요.
                raise
    sent = send("POST", f"{hook}?wait=true", body)
    with connect() as conn:
        conn.execute(SAVE, [sent["id"]])
