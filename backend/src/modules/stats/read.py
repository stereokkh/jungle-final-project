"""현황 숫자를 DB에서 읽어요. 웹 화면(router.py)과 디스코드(discord.py)가 함께 써요."""

import time
from collections import Counter
from datetime import UTC, datetime

from src.db import connect

STARTED = datetime.now(UTC)
PLAN_BYTES = 50 * 10**12  # 영상 CloudFront Pro 요금제의 한 달 전송량
SERVERS = {"main": "메인 서버", "live": "라이브 서버"}

# 보는 기간(시간) → 차트 막대 하나의 길이
BARS = {1: "5 minutes", 24: "1 hour", 168: "6 hours", 720: "1 day"}
# 막대는 한국 시간 0시에 맞춰요. 숫자, 차트, 표가 모두 같은 SINCE부터 세요.
BIN = "date_bin(%(bar)s::interval, {}, '2026-01-01T00:00+09')"
NOW = BIN.format("now()")
SINCE = f"{NOW} - make_interval(hours => %(hours)s) + %(bar)s::interval"
ALL_BARS = f"SELECT generate_series({SINCE}, {NOW}, %(bar)s::interval) AS at"

SERIES = f"""
WITH bars AS ({ALL_BARS}),
api AS (SELECT {BIN.format("at")} AS bar, sum(calls) AS calls,
               sum(calls) FILTER (WHERE status >= 500) AS errors
        FROM api_stats WHERE at >= {SINCE} GROUP BY bar),
ai AS (SELECT {BIN.format("created_at")} AS bar,
              count(*) AS calls, sum(cost_usd) AS cost
       FROM ai_calls WHERE created_at >= {SINCE} GROUP BY bar)
SELECT bars.at,
       coalesce(api.calls, 0)::int AS api_calls,
       coalesce(api.errors, 0)::int AS api_errors,
       coalesce(ai.calls, 0)::int AS ai_calls,
       coalesce(ai.cost, 0)::float8 AS ai_cost_usd
FROM bars LEFT JOIN api ON api.bar = bars.at LEFT JOIN ai ON ai.bar = bars.at
ORDER BY bars.at
"""
# 서버가 꺼져 있던 때는 0이 아니라 NULL이에요. 사용률은 가장 높았던 값을 봐요.
SERVER_SERIES = f"""
WITH bars AS ({ALL_BARS}),
s AS (SELECT server, {BIN.format("at")} AS bar, max(cpu) AS cpu, max(memory) AS memory,
             sum(sent_bytes)::bigint AS sent_bytes, max(broadcasts) AS broadcasts
      FROM server_stats WHERE at >= {SINCE} GROUP BY server, bar)
SELECT bars.at, s.cpu, s.memory, s.sent_bytes, s.broadcasts
FROM bars LEFT JOIN s ON s.bar = bars.at AND s.server = %(server)s
ORDER BY bars.at
"""
# 두 번(2분) 넘게 소식이 없으면 꺼진 것으로 봐요.
SERVER_NOW = """
SELECT DISTINCT ON (server) *, at > now() - interval '150 seconds' AS running
FROM server_stats ORDER BY server, at DESC
"""
CALLS = f"""SELECT route, status, ms, sum(calls)::int AS calls, max(at) AS last_at
FROM api_stats WHERE at >= {SINCE} GROUP BY route, status, ms"""
PEAK = f"""SELECT at, sum(calls)::int AS calls FROM api_stats
WHERE at >= {SINCE} GROUP BY at ORDER BY calls DESC, at DESC LIMIT 1"""
AI = f"""
SELECT part, provider, model, unit, count(*) AS calls,
       count(*) FILTER (WHERE NOT ok) AS failed,
       count(*) FILTER (WHERE cost_usd IS NULL) AS unknown_calls,
       coalesce(sum(input_amount), 0)::bigint AS input_amount,
       coalesce(sum(output_amount), 0)::bigint AS output_amount,
       sum(cost_usd)::float8 AS cost_usd
FROM ai_calls WHERE created_at >= {SINCE}
GROUP BY part, provider, model, unit ORDER BY sum(cost_usd) DESC NULLS LAST, calls DESC
"""
JOBS = """SELECT type, status, count(*) AS count FROM ai_jobs
GROUP BY type, status ORDER BY 1, 2"""


def p95(by_ms: Counter) -> int | None:
    """요청 100개 가운데 95개가 이 시간(ms) 안에 끝났어요."""
    seen, total = 0, by_ms.total()
    for ms in sorted(by_ms):
        seen += by_ms[ms]
        if seen >= total * 0.95:
            return ms
    return None


def summary(rows: list[dict]) -> dict:
    by_ms = Counter()
    for row in rows:
        by_ms[row["ms"]] += row["calls"]
    return {
        "calls": by_ms.total(),
        "errors": sum(r["calls"] for r in rows if r["status"] >= 500),
        "rejected": sum(r["calls"] for r in rows if 400 <= r["status"] < 500),
        "p95_ms": p95(by_ms),
    }


def group(rows: list[dict], *names: str) -> dict[tuple, list[dict]]:
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        groups.setdefault(tuple(row[n] for n in names), []).append(row)
    return groups


def find_problems(stats: dict, traffic: dict) -> list[dict]:
    """사람이 봐야 할 것만 골라요. to는 웹 화면에서 자세한 내용이 있는 곳이에요."""
    api, ai, servers = stats["api"], stats["ai"], stats["servers"]
    found = []

    def add(bad, server, to, text):
        if bad:
            found.append({"server": server, "to": to, "text": text})

    main, live = servers.get("main"), servers.get("live")
    dead = "API가 응답하지 않습니다. 검색과 영상 목록이 안 될 수 있습니다."
    add(main and main["running"] and main["api_ok"] is False, "main", "server", dead)

    calls, errors, p95_ms = api["calls"], api["errors"], api["p95_ms"] or 0
    share = f"{errors / calls * 100:.1f}%" if calls else ""
    add(errors, "main", "errors", f"서버 오류가 {errors:,}번 있었습니다 ({share}).")
    slow = f"응답이 느립니다. 100번 중 5번은 {p95_ms / 1000:g}초 가까이 걸립니다."
    add(p95_ms > 2000, "main", "api", slow)

    limits = {"cpu": ("CPU", 80), "memory": ("메모리", 85), "disk": ("디스크", 80)}
    for server, name in SERVERS.items():
        now = servers.get(server)
        if not now or not now["running"]:
            continue
        for key, (label, limit) in limits.items():
            text = f"{name}의 {label} 사용률이 {now[key]}%입니다."
            add(now[key] >= limit, server, "server", text)
    stopped = "메인 서버의 상태 기록이 멈췄습니다."
    add(main and not main["running"], "main", "server", stopped)
    # 라이브 서버는 방송할 때만 켜요. 방송 중에 꺼졌을 때만 문제예요.
    silent = (stats["now"] - live["at"]).total_seconds() if live else 0
    gone = live and not live["running"] and silent < 3600
    taken = "라이브 서버가 응답하지 않습니다. 메인 서버가 방송을 이어받고 있습니다."
    add(gone and main and main["broadcasts"] > 0, "live", "server", taken)

    jobs = sum(j["count"] for j in stats["jobs"] if j["status"] == "failed")
    add(jobs, "main", "server", f"실패한 AI 작업이 {jobs:,}개 있습니다.")
    failed = sum(a["failed"] for a in ai)
    add(failed, None, "ai", f"실패한 AI 호출이 {failed:,}번 있었습니다.")
    unknown = sum(a["unknown_calls"] for a in ai)
    text = f"금액을 모르는 AI 호출이 {unknown:,}번 있습니다. 실제 비용은 더 많습니다."
    add(unknown, None, "ai", text)
    used = traffic.get("video_bytesdownloaded", 0) / PLAN_BYTES
    text = f"이번 달 영상 전송량이 요금제 50TB의 {used:.0%}입니다."
    add(used >= 0.8, None, "aws", text)
    return found


def collect(hours: int) -> dict:
    period = {"hours": hours, "bar": BARS[hours]}
    start = time.perf_counter()
    with connect() as conn:
        db_ms = round((time.perf_counter() - start) * 1000)

        def rows_of(sql, **more):
            return conn.execute(sql, period | more).fetchall()

        series, rows, ai = rows_of(SERIES), rows_of(CALLS), rows_of(AI)
        peak = conn.execute(PEAK, period).fetchone()
        jobs = conn.execute(JOBS).fetchall()
        counting = conn.execute("SELECT EXISTS (TABLE api_stats) AS yes").fetchone()
        servers = {
            row.pop("server"): row for row in conn.execute(SERVER_NOW).fetchall()
        }
        server_series = {name: rows_of(SERVER_SERIES, server=name) for name in SERVERS}
        saved = conn.execute(
            "SELECT data -> 'traffic' AS traffic FROM aws_usage"
        ).fetchone()
    routes = [
        {"route": route, **summary(g)} for (route,), g in group(rows, "route").items()
    ]
    errors = [
        {
            "route": route,
            "status": status,
            "calls": sum(r["calls"] for r in g),
            "last_at": max(r["last_at"] for r in g),
        }
        for (route, status), g in group(rows, "route", "status").items()
        if status >= 400
    ]
    stats = {
        "now": datetime.now(UTC),
        "since": series[0]["at"],
        "api": {
            **summary(rows),
            "peak": peak,
            "started_at": STARTED,
            "db_ms": db_ms,
            "counting": counting["yes"],
        },
        "routes": sorted(routes, key=lambda r: -r["calls"]),
        "errors": sorted(errors, key=lambda e: (e["status"] < 500, -e["calls"])),
        "series": series,
        "ai": ai,
        "jobs": jobs,
        "servers": servers,
        "server_series": server_series,
    }
    traffic = (saved and saved["traffic"]) or {}
    return {**stats, "problems": find_problems(stats, traffic)}
