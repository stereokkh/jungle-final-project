import json
import threading
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_users_history import client, db, headers  # noqa: F401

from src.errors import add_error_handlers
from src.modules.stats import aws, discord, record

counted = FastAPI()
add_error_handlers(counted)
counted.middleware("http")(record.count_calls)


@counted.get("/api/v1/videos/{video_id}")
def one_video(video_id: str):
    if video_id == "broken":
        raise RuntimeError("일부러 낸 오류")


@counted.get("/api/v1/admin/stats")
def hidden():
    pass


@pytest.fixture(autouse=True)
def no_leftover():
    record.counts.clear()


@pytest.fixture
def admin(db):  # noqa: F811
    return headers("admin", "test-admin")


def stats(who, hours=24):
    return client.get(f"/api/v1/admin/stats?hours={hours}", headers=who).json()


def add(db, ago, route, status, ms, calls):  # noqa: F811
    db.execute(
        """INSERT INTO api_stats VALUES
           (date_bin('5 minutes', now() - %s::interval, 'epoch'),
            %s, %s, %s, %s)""",
        [ago, route, status, ms, calls],
    )


def test_admin_only(db):  # noqa: F811
    for path in ("stats", "aws"):
        assert client.get(f"/api/v1/admin/{path}").status_code == 401
        who = headers("demo1")
        assert client.get(f"/api/v1/admin/{path}", headers=who).status_code == 403


def test_calls_are_counted_and_saved(admin, db):  # noqa: F811
    site = TestClient(counted, raise_server_exceptions=False)
    for path in ("videos/a", "videos/b", "videos/broken", "admin/stats", "wp-login"):
        site.get(f"/api/v1/{path}")
    site.options("/api/v1/videos/a")
    record.flush()
    record.flush()  # 두 번 저장해도 한 번만 더해져요
    site.get("/api/v1/videos/c")
    record.flush()

    body = stats(admin)
    route = "GET /videos/{video_id}"
    seen = {
        r["route"]: (r["calls"], r["errors"], r["rejected"]) for r in body["routes"]
    }
    assert seen == {route: (4, 1, 0), "없는 주소": (1, 0, 1)}
    assert body["api"]["calls"] == 5
    assert [(p["route"], p["status"]) for p in body["errors"]] == [
        (route, 500),
        ("없는 주소", 404),
    ]


def test_counts_survive_a_db_failure(admin, monkeypatch):
    record.add("GET /x", 200, 0.137)
    with monkeypatch.context() as broken:
        broken.setattr(record, "connect", lambda: 1 / 0)
        record.flush()
    record.flush()
    api = stats(admin)["api"]
    assert (api["calls"], api["p95_ms"]) == (1, 150)


def test_periods_and_sums(admin, db):  # noqa: F811
    add(db, "0 minutes", "GET /a", 200, 100, 95)
    add(db, "0 minutes", "GET /a", 200, 3000, 5)
    add(db, "3 days", "GET /a", 500, 5000, 300)
    db.execute(
        """INSERT INTO ai_calls
             (part, provider, model, unit, input_amount, cost_usd, ok)
           VALUES ('voice', 'x', 'm', 'audio_ms', 1000, 0.5, true),
                  ('voice', 'x', 'm', 'audio_ms', NULL, NULL, false)"""
    )
    day, week = stats(admin, 24), stats(admin, 168)["api"]
    voice, api = day["ai"][0], day["api"]
    assert (api["calls"], api["errors"], api["p95_ms"]) == (100, 0, 100)
    assert (week["calls"], week["errors"], week["peak"]["calls"]) == (400, 300, 300)
    for hours, bars in ((1, 12), (24, 24), (168, 28), (720, 30)):
        body = stats(admin, hours)
        assert len(body["series"]) == bars
        api, ai = ([b[k] for b in body["series"]] for k in ("api_calls", "ai_cost_usd"))
        assert (sum(api), sum(ai)) == (body["api"]["calls"], 0.5)
    assert (voice["calls"], voice["failed"], voice["unknown_calls"]) == (2, 1, 1)
    assert (voice["input_amount"], voice["cost_usd"]) == (1000, 0.5)
    assert client.get("/api/v1/admin/stats?hours=5", headers=admin).status_code == 422


def test_video_costs_follow_the_period(admin, db):  # noqa: F811
    db.execute(
        """INSERT INTO ai_calls
             (part, provider, model, unit, cost_usd, created_at) VALUES
           ('voice', 'x', 'm', 'token', 1, now()),
           ('voice', 'x', 'm', 'token', 2, now() - interval '2 days')"""
    )
    for since, usd in ((None, 3), (stats(admin)["since"], 1)):
        query = {"since": since} if since else {}
        body = client.get("/api/v1/admin/costs", params=query, headers=admin).json()
        assert Decimal(body["total"]["cost_usd"]) == usd


def group(service, kind, usd):
    return {"Keys": [service, kind], "Metrics": {"UnblendedCost": {"Amount": usd}}}


class FakeAws:
    """비용은 두 쪽으로 나눠 주고, 물어본 횟수를 세요. 전송량은 물어볼 때마다 늘어요."""

    asked = 0
    traffic = 0
    broken = False

    def get_cost_and_usage(self, NextPageToken=None, **ask):
        FakeAws.asked += 1
        if FakeAws.broken:
            raise TimeoutError
        today = datetime.now(UTC).date()
        old = str(today.replace(day=1) - timedelta(days=1))
        if NextPageToken is None:
            groups = [group("EC2", "Usage", "9")]
            result = {"TimePeriod": {"Start": old}, "Groups": groups}
            return {"ResultsByTime": [result], "NextPageToken": "2"}
        groups = [group("EC2", "Usage", "1.5"), group("S3", "Usage", "0.25")]
        groups.append(group("EC2", "Credit", "-1.5"))
        result = {"TimePeriod": {"Start": str(today)}, "Groups": groups}
        return {"ResultsByTime": [result]}

    def get_metric_data(self, **ask):
        FakeAws.traffic += 1
        ids = [q["Id"] for q in ask["MetricDataQueries"]]
        values = [1.0, float(FakeAws.traffic)]
        return {"MetricDataResults": [{"Id": i, "Values": values} for i in ids]}


def test_aws_costs_daily_and_traffic_hourly(admin, db, monkeypatch):  # noqa: F811
    def read():
        return client.get("/api/v1/admin/aws", headers=admin).json()

    def no_permission(name):
        raise PermissionError("비밀 정보가 든 글")

    for name, value in (("asked", 0), ("traffic", 0), ("broken", True)):
        monkeypatch.setattr(FakeAws, name, value)
    monkeypatch.setattr(aws, "client", no_permission)
    assert read() == {"fetched_at": None, "data": None, "error": "PermissionError"}
    monkeypatch.setattr(aws, "client", lambda name: FakeAws())
    assert read()["data"] is None  # 실패하면 한 시간 뒤에 다시 물어봐요

    later = "UPDATE aws_usage SET tried_at = now() - interval '2 hours'"
    db.execute(later)
    assert read()["data"] is None  # 비용 없이 전송량만 있으면 화면이 읽지 못해요

    monkeypatch.setattr(FakeAws, "broken", False)
    db.execute(later)
    data = read()["data"]
    assert (data["month_usd"], data["credit_usd"]) == ("1.75", "-1.5")
    assert [s["name"] for s in data["services"]] == ["EC2", "S3"]
    assert [d["usd"] for d in data["days"]] == ["9", "1.75"]
    assert data["traffic"]["video_bytesdownloaded"] == 3
    asked = FakeAws.asked
    assert read()["data"] == data  # 한 시간 안에는 저장한 값을 써요

    db.execute(later)
    hourly = read()["data"]
    assert hourly == {**data, "traffic": {k: 4 for k in data["traffic"]}}
    assert FakeAws.asked == asked  # 비용은 하루가 지나야 다시 물어봐요

    # 비용을 받지 못해도 전송량은 새것이에요. 비용은 다음 시간에 다시 물어봐요.
    db.execute("UPDATE aws_usage SET fetched_at = now() - interval '25 hours'")
    monkeypatch.setattr(FakeAws, "broken", True)
    for traffic in (5, 6):
        db.execute(later)
        body = read()
        assert body["error"] == "TimeoutError"
        assert body["data"]["month_usd"] == "1.75"
        assert body["data"]["traffic"]["video_bytesdownloaded"] == traffic
    assert FakeAws.asked == asked + 2


def test_real_app_counts_calls():
    from src.main import app

    site = TestClient(app)
    for path in ("videos?size=0", "health", "admin/stats"):
        site.get(f"/api/v1/{path}")
    assert [key[1:3] for key in record.counts] == [("GET /videos", 422)]


def server(db, name, ago, broadcasts=0, cpu=10, disk=20, api_ok=None):  # noqa: F811
    db.execute(
        """INSERT INTO server_stats VALUES
           (%s, now() - %s::interval, %s, 30, %s, 5000000, 1000, %s, now(), %s)""",
        [name, ago, cpu, disk, broadcasts, api_ok],
    )


def test_two_servers(admin, db):  # noqa: F811
    assert stats(admin)["servers"] == {}
    server(db, "main", "0 minutes", broadcasts=1)
    body = stats(admin)
    assert (body["servers"]["main"]["running"], body["problems"]) == (True, [])

    # 라이브 서버가 방송 중에 꺼지면 알리고, 방송이 없으면 일부러 끈 것으로 봐요.
    server(db, "live", "5 minutes", broadcasts=1, cpu=95)
    body = stats(admin)
    assert body["servers"]["live"]["running"] is False
    assert [p["server"] for p in body["problems"]] == ["live"]
    live = [bar["cpu"] for bar in body["server_series"]["live"]]
    assert (len(live), max(c or 0 for c in live)) == (24, 95)
    assert live.count(None) >= 22  # 꺼져 있던 때는 0이 아니라 빈칸이에요
    db.execute("UPDATE server_stats SET broadcasts = 0, disk = 90")
    texts = [p["text"] for p in stats(admin)["problems"]]
    assert texts == ["메인 서버의 디스크 사용률이 90%입니다."]
    db.execute("UPDATE server_stats SET disk = 20, api_ok = false")
    assert "API가 응답하지 않습니다" in stats(admin)["problems"][0]["text"]


@pytest.fixture
def channel(monkeypatch):
    """가짜 디스코드. 보낸 메시지를 번호별로 갖고 있어요."""
    messages, calls = {}, []

    class Discord(BaseHTTPRequestHandler):
        def reply(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            number = self.path.rsplit("/", 1)[-1]
            calls.append(self.command)
            if self.command == "POST":
                assert self.path == "/hook?wait=true"
                number = str(len(calls))
            elif number not in messages:
                self.send_response(404)
                self.end_headers()
                return
            messages[number] = body
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"id": number}).encode())

        do_POST = do_PATCH = reply

        def log_message(self, *args):
            pass

    site = HTTPServer(("127.0.0.1", 0), Discord)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    hook = f"http://127.0.0.1:{site.server_port}/hook"
    monkeypatch.setattr(aws, "client", lambda name: FakeAws())
    yield hook, messages, calls
    site.shutdown()


def test_discord_keeps_one_message(db, channel):  # noqa: F811
    hook, messages, calls = channel
    discord.publish(hook)  # 기록이 하나도 없어도 나와요
    ((_, body),) = messages.items()
    assert discord.NOT_YET in str(body["embeds"][2]["fields"])  # 0번으로 보이면 안 돼요
    server(db, "main", "0 minutes")
    add(db, "0 minutes", "GET /videos", 200, 100, 1234)
    discord.publish(hook)
    assert (calls, len(messages)) == (["POST", "PATCH"], 1)

    messages.clear()  # 누가 메시지를 지우면 새로 띄워요
    discord.publish(hook)
    assert calls[2:] == ["PATCH", "POST"]
    ((_, body),) = messages.items()
    live, main, total = body["embeds"]
    assert "꺼져 있습니다" in live["description"]
    assert (live["title"], live["color"]) == ("⚫ 라이브 서버 (꺼짐)", 0x8A8F98)
    assert "**영상 목록** 1,234번" in main["fields"][-1]["value"]
    assert "24시간 1,234번" in str(total["fields"])
    assert total["fields"][-1]["value"].endswith(":T>")  # 갱신될 때마다 글자가 바뀌어요


def test_discord_limits(db, channel):  # noqa: F811
    # 디스코드는 메시지 하나에 6,000자, 칸 하나에 1,024자까지만 받아요.
    server(db, "main", "0 minutes", cpu=100, disk=99)
    server(db, "live", "0 minutes", cpu=100, disk=99, broadcasts=30)
    for i in range(12):
        add(db, f"{i} hours", f"GET /{'길' * 60}{i}", 500, 60000, 10**7)
    db.execute(
        """INSERT INTO ai_calls (part, provider, model, unit, ok)
           SELECT 'voice', 'x', 'm', 'token', false FROM generate_series(1, 50)"""
    )
    embeds = discord.message()["embeds"]
    texts = [e["title"] + e["description"] + str(e.get("footer")) for e in embeds]
    fields = [f for e in embeds for f in e["fields"]]
    texts += [f["name"] + f["value"] for f in fields]
    assert sum(map(len, texts)) < 6000
    assert all(0 < len(f["value"]) <= 1024 and len(f["name"]) <= 256 for f in fields)
