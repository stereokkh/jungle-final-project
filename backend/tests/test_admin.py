from datetime import datetime
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from test_upload import aws, member, upload  # noqa: F401
from test_users_history import client, db, error, headers, login  # noqa: F401

from src.api import api

API = "/api/v1"
# 시청자가 보는 영상 목록
site = FastAPI()
site.include_router(api)
site = TestClient(site)


@pytest.fixture
def admin(db):  # noqa: F811
    who = headers("admin", "test-admin")

    def call(method, path, **body):
        json = body or None
        return client.request(method, f"{API}/admin{path}", json=json, headers=who)

    return call


def ids(res):
    return [item["video_id"] for item in res.json()["items"]]


def test_videos_are_sorted_into_work_states(db, admin):  # noqa: F811
    db.execute(
        """UPDATE videos SET description_status = 'done', captions_status = 'failed'
           WHERE video_id = 'a';
           UPDATE videos SET description_status = 'done', has_audio = false
           WHERE video_id = 'b';
           UPDATE videos SET description_status = 'processing',
                  captions_status = 'queued' WHERE video_id = 'c'"""
    )
    body = admin("GET", "/videos").json()
    assert body["counts"] == {
        "all": 4, "failed": 1, "processing": 1, "queued": 0, "done": 1, "waiting": 1,
    }  # fmt: skip
    for work, video_id in [("failed", "a"), ("done", "b"), ("processing", "c")]:
        assert ids(admin("GET", f"/videos?work={work}")) == [video_id]
    # 영상을 올렸지만 해설과 자막을 아직 시키지 않은 것은 끝난 것으로 세지 않아요.
    assert ids(admin("GET", "/videos?work=waiting")) == ["hidden"]


def test_find_videos(db, admin):  # noqa: F811
    db.execute(
        """UPDATE videos SET title = '100% 김치 Stew', category = '교육',
                             created_at = now() - interval '1 day'
           WHERE video_id = 'b'"""
    )
    assert ids(admin("GET", "/videos?q=stew")) == ["b"]
    assert ids(admin("GET", "/videos?q=0%25")) == ["b"]  # %도 글자로 찾아요
    assert len(ids(admin("GET", "/videos?q=집밥"))) == 4  # 채널 이름
    assert ids(admin("GET", "/videos?category=교육&status=published")) == ["b"]
    assert ids(admin("GET", "/videos?status=review")) == ["hidden"]
    assert ids(admin("GET", "/videos?origin=collected")) == []
    assert ids(admin("GET", "/videos?sort=old&size=1")) == ["b"]
    page = admin("GET", "/videos?size=3&page=2").json()
    assert (len(page["items"]), page["next_page"]) == (1, None)
    assert admin("GET", "/videos?q=%00").status_code == 422


def test_hidden_video_disappears_until_shown_again(db, admin):  # noqa: F811
    assert site.get(f"{API}/videos/a").status_code == 200
    published = site.get(f"{API}/videos/a").json()["published_at"]
    assert admin("POST", "/videos/a/hide").json()["status"] == "hidden"
    assert site.get(f"{API}/videos/a").status_code == 404
    assert "a" not in ids(site.get(f"{API}/videos"))
    assert error(admin("POST", "/videos/a/hide")) == (409, "wrong_status")
    assert admin("POST", "/videos/a/show").json()["status"] == "published"
    assert site.get(f"{API}/videos/a").json()["published_at"] == published
    # 올린 사람이 아직 공개하지 않은 영상을 관리자가 공개하지는 못해요.
    assert error(admin("POST", "/videos/hidden/show")) == (409, "wrong_status")
    assert error(admin("POST", "/videos/none/hide")) == (404, "video_not_found")


def test_owner_cannot_publish_a_stopped_video(db, aws, admin):  # noqa: F811
    owner = member(1)
    video_id = upload(aws, owner)
    db.execute("UPDATE videos SET status = 'hidden' WHERE video_id = %s", [video_id])
    res = client.post(f"{API}/studio/videos/{video_id}/publish", headers=owner)
    assert error(res) == (409, "not_ready")


def test_retry_only_failed_jobs(db, admin):  # noqa: F811
    db.execute(
        "INSERT INTO ai_jobs (video_id, type, version) VALUES ('a', 'captions', 1)"
    )
    url = "/videos/a/retry"
    assert error(admin("POST", url, type="captions")) == (409, "not_failed")
    db.execute(
        """UPDATE ai_jobs SET status = 'failed', attempts = 3,
                  error = '{"code": "x", "message": "y"}';
           UPDATE videos SET captions_status = 'failed' WHERE video_id = 'a'"""
    )
    assert admin("POST", url, type="captions").json()["captions_status"] == "queued"
    jobs = db.execute("SELECT status, attempts FROM ai_jobs").fetchall()
    assert jobs == [("queued", 0)]
    assert error(admin("POST", url, type="description")) == (409, "not_failed")
    assert error(admin("POST", "/videos/none/retry", type="captions"))[0] == 404


def test_retry_conversion(db, aws, admin):  # noqa: F811
    video_id = upload(aws, member(1))
    db.execute(
        """UPDATE videos SET status = 'failed', fail_reason = '까닭',
                  convert_job = 'old', created_at = now() - interval '1 day'
           WHERE video_id = %s""",
        [video_id],
    )
    url = f"/videos/{video_id}/retry"
    aws["s3"].add_client_error("head_object", "404", http_status_code=404)
    assert error(admin("POST", url, type="convert")) == (409, "file_missing")
    row = "SELECT status, convert_job, retried_at FROM videos WHERE video_id = %s"
    assert db.execute(row, [video_id]).fetchone() == ("failed", "old", None)

    aws["s3"].add_response("head_object", {})
    body = admin("POST", url, type="convert").json()
    assert (body["status"], body["fail_reason"]) == ("processing", None)
    status, job, retried_at = db.execute(row, [video_id]).fetchone()
    assert (status, job) == ("processing", None) and retried_at


def test_suspended_member_is_logged_out_until_restored(db, admin):  # noqa: F811
    who = headers("demo1")
    user_id = client.post(f"{API}/login", json={"account": "demo1"}).json()["user"][
        "id"
    ]
    assert client.get(f"{API}/history", headers=who).status_code == 200
    url, why = f"/users/{user_id}/suspend", "저작권 침해"
    assert error(admin("POST", url)) == (422, "invalid_request")
    assert error(admin("POST", url, reason="그냥")) == (422, "invalid_request")
    assert client.get(f"{API}/history", headers=who).status_code == 200
    suspended = admin("POST", url, reason=why).json()
    assert suspended["suspended_at"] and suspended["suspended_reason"] == why
    assert client.get(f"{API}/history", headers=who).status_code == 401
    assert error(login("demo1")) == (403, "suspended")
    assert login("demo1").json()["error"]["reason"] == why
    # 사유를 적는 칸이 생기기 전에 정지한 계정
    db.execute("UPDATE users SET suspended_reason = NULL WHERE id = %s", [user_id])
    assert error(login("demo1")) == (403, "suspended")
    assert "reason" not in login("demo1").json()["error"]
    admin("POST", url, reason=why)
    restored = admin("POST", f"/users/{user_id}/restore").json()
    assert restored["suspended_at"] is restored["suspended_reason"] is None
    assert client.get(f"{API}/history", headers=who).status_code == 401
    assert login("demo1").status_code == 200

    boss = db.execute("SELECT id FROM users WHERE is_admin").fetchone()[0]
    refused = admin("POST", f"/users/{boss}/suspend", reason=why)
    assert error(refused) == (403, "forbidden")
    missing = admin("POST", "/users/999/suspend", reason=why)
    assert error(missing) == (404, "user_not_found")


def test_users_list_leaves_out_collected_channels(db, admin):  # noqa: F811
    db.execute(
        """INSERT INTO users (account, name) VALUES ('UC1', '유튜버');
           INSERT INTO channels (source_id, name, user_id)
           SELECT 'UC1', '유튜버', id FROM users WHERE account = 'UC1'"""
    )
    member(1)
    db.execute("UPDATE channels SET user_id = (SELECT max(id) FROM users) WHERE id = 1")
    body = admin("GET", "/users").json()
    assert body["counts"] == {"all": 7, "member": 1, "demo": 5, "admin": 1}
    assert [u["kind"] for u in body["items"]] == ["admin", "member"] + ["demo"] * 5
    person = body["items"][1]
    assert (person["name"], person["channel"], person["videos"]) == (
        "회원 1",
        "집밥",
        4,
    )
    assert "account" not in person
    assert [u["name"] for u in admin("GET", "/users?q=집").json()["items"]] == [
        "회원 1"
    ]
    assert len(admin("GET", "/users?kind=demo&size=2").json()["items"]) == 2


def test_report_from_viewer_to_close(db, admin):  # noqa: F811
    who = member(1)
    url = f"{API}/videos/a/reports"
    body = {"reason": "저작권 침해", "detail": " 제 영상이에요 "}
    assert client.post(url, json=body, headers=who).status_code == 204
    assert client.post(url, json={"reason": "아무거나"}, headers=who).status_code == 422
    hidden = client.post(f"{API}/videos/hidden/reports", json=body, headers=who)
    assert error(hidden) == (404, "video_not_found")

    found = admin("GET", "/reports?state=new").json()
    assert found["counts"] == {"all": 1, "new": 1, "closed": 0}
    [item] = found["items"]
    assert (item["detail"], item["video"]["title"]) == ("제 영상이에요", "영상 a")
    assert item["video"]["channel"] == "집밥"
    assert "user_id" not in item  # 누가 신고했는지는 보내지 않아요
    closed = admin("POST", f"/reports/{item['id']}/close").json()["closed_at"]
    assert admin("POST", f"/reports/{item['id']}/close").json()["closed_at"] == closed
    assert admin("GET", "/reports?state=new").json()["items"] == []
    assert error(admin("POST", "/reports/99/close")) == (404, "report_not_found")

    for _ in range(8):
        client.post(url, json=body, headers=who)
    assert error(client.post(url, json=body, headers=who))[0] == 429


CALLS = """
INSERT INTO ai_calls (part, provider, model, unit, video_id, job_key, cost_usd, ok)
VALUES ('description', 'x', 'm', 'token', 'a', 'a:description:9', 5, true),
       ('description', 'x', 'm', 'token', 'a', 'a:description:10', 0.1, true),
       ('description', 'x', 'm', 'char', 'a', 'a:description:10', NULL, false),
       ('sound', 'x', 'm', 'token', 'a', 'a:captions:1', 0.02, true),
       ('sound', 'x', 'm', 'token', 'b', 'b:captions:1', NULL, true),
       ('voice', 'x', 'm', 'token', NULL, NULL, 0.5, true);
UPDATE videos SET description_status = 'done', captions_status = 'done',
                  duration_ms = 300000 WHERE video_id = 'a';
"""


def test_latest_costs_and_ten_minutes(db, admin):  # noqa: F811
    db.execute(CALLS)
    every = admin("GET", "/costs").json()
    latest = admin("GET", "/costs?latest=true").json()
    assert Decimal(every["video_total"]["cost_usd"]) == Decimal("5.12")
    assert Decimal(latest["video_total"]["cost_usd"]) == Decimal(
        "0.12"
    )  # 10이 9보다 최근
    assert latest["total"] == every["total"]  # 쓴 돈의 합계는 고르지 않아요
    assert (latest["video_count"], latest["video_total"]["unpriced_calls"]) == (2, 1)
    # 5분 영상이라 10분이면 두 배예요. 자막만 있는 b는 빼요.
    ten = latest["ten_minutes"]
    assert (ten["videos"], Decimal(ten["description"])) == (1, Decimal("0.2"))
    assert Decimal(ten["sound"]) == Decimal("0.04")
    assert ten == every["ten_minutes"]


def test_costs_of_one_video(db, admin):  # noqa: F811
    db.execute(CALLS)
    db.execute(
        "UPDATE videos SET published_at = now() - interval '1 h' WHERE video_id='a'"
    )
    body = admin("GET", "/costs/a").json()
    assert (body["calls"], body["failed_calls"], body["unpriced_calls"]) == (4, 1, 0)
    assert (body["calls_after_publish"], len(body["items"])) == (4, 4)
    assert body["channel"] == "집밥"
    empty = admin("GET", "/costs/c").json()
    assert (empty["calls"], empty["cost_usd"], empty["items"]) == (0, None, [])
    assert error(admin("GET", "/costs/none")) == (404, "video_not_found")


def test_overview(db, admin):  # noqa: F811
    db.execute(CALLS)
    db.execute("UPDATE videos SET captions_status = 'failed' WHERE video_id = 'b'")
    db.execute("INSERT INTO reports (video_id, reason) VALUES ('a', '기타')")
    body = admin("GET", "/overview").json()
    assert body["failed"] == {
        "videos": 1, "convert": 0, "description": 0, "captions": 1,
        "titles": ["영상 b"],
    }  # fmt: skip
    assert (body["new_reports"], body["unpriced_titles"]) == (1, ["영상 b"])
    assert len(body["recent"]) == 3
    start = datetime.fromisoformat(body["month_start"])
    assert (start.hour, start.minute) == (15, 0)  # 한국 0시는 UTC로 15시예요
