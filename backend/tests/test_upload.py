import json
from unittest.mock import ANY

import boto3
import psycopg
import pytest
from botocore.stub import Stubber
from psycopg.rows import dict_row
from test_users_history import client, db, error, headers  # noqa: F401

from src.config import settings
from src.modules.stats.aws import CDN
from src.modules.upload import convert, router
from src.modules.users.auth import new_token

URL = "/api/v1/studio/videos"
NEW = {"title": " 김치찌개 ", "category": "요리", "size_bytes": 1000}
REAL_AWS = convert.aws
KEYS = {"aws_access_key_id": "x", "aws_secret_access_key": "x"}


@pytest.fixture
def aws(db, monkeypatch):  # noqa: F811
    """진짜 AWS를 부르지 않아요. 대신 보내는 값의 모양은 AWS 정의대로 검사해요."""
    stubs = {}
    for name in ("s3", "mediaconvert", "cloudfront"):
        fake = boto3.client(name, region_name=convert.REGION, **KEYS)
        stubs[name] = Stubber(fake)
        stubs[name].activate()
    for module in (convert, router):
        monkeypatch.setattr(module, "aws", lambda name: stubs[name].client)
    monkeypatch.setattr(settings, "media_bucket", "bucket")
    monkeypatch.setattr(settings, "media_url", "https://cdn")
    monkeypatch.setattr(settings, "convert_role", "arn:aws:iam::123456789012:role/x")
    return stubs


def probe(seconds=60.0, audio=True, width=1920, height=1080, fps=30):
    rate = {"Numerator": fps, "Denominator": 1}
    shape = {"Width": width, "Height": height, "FrameRate": rate}
    tracks = [{"TrackType": "video", "VideoProperties": shape}]
    tracks += [{"TrackType": "audio"}] if audio else []
    return {"ProbeResults": [{"Container": {"Duration": seconds, "Tracks": tracks}}]}


def job(status):
    settings = {"Role": "r", "Settings": {}}
    return {"Job": {"Id": "job-1", "Status": status, **settings}}


def member(number):
    """회사 계정으로 로그인한 사람"""
    with psycopg.connect(settings.database_url, row_factory=dict_row) as conn:
        user = conn.execute(
            """INSERT INTO users (account, name) VALUES (%s, %s)
               ON CONFLICT (account) DO UPDATE SET name = excluded.name RETURNING *""",
            [f"kakao:{number}", f"회원 {number}"],
        ).fetchone()
        return {"Authorization": f"Bearer {new_token(conn, user).token}"}


def test_demo_accounts_cannot_upload(aws):
    res = client.post(URL, json=NEW, headers=headers("demo1"))
    assert error(res) == (403, "forbidden")


def upload(aws, who):
    """파일을 다 올려서 processing이 된 영상"""
    video_id = client.post(URL, json=NEW, headers=who).json()["video_id"]
    aws["s3"].add_response("head_object", {})
    res = client.post(f"{URL}/{video_id}/uploaded", headers=who)
    assert res.json()["status"] == "processing"
    return video_id


def convert_all(aws, info):
    aws["mediaconvert"].add_response("probe", info)
    aws["mediaconvert"].add_response("create_job", job("SUBMITTED"))
    convert.check()


def mine(who, video_id):
    return client.get(f"{URL}/{video_id}", headers=who).json()


def test_upload_convert_edit_and_publish(db, aws):  # noqa: F811
    who = member(1)
    video_id = upload(aws, who)
    convert_all(aws, probe())
    assert mine(who, video_id)["status"] == "processing"
    aws["mediaconvert"].add_response("get_job", job("PROGRESSING"))
    convert.check()
    assert mine(who, video_id)["status"] == "processing"

    aws["mediaconvert"].add_response("get_job", job("COMPLETE"))
    names = [f"hls/{video_id}/thumb.000000{n}.jpg" for n in (0, 1)]
    aws["s3"].add_response("list_objects_v2", {"Contents": [{"Key": n} for n in names]})
    convert.check()
    video = mine(who, video_id)
    assert (video["status"], video["title"]) == ("review", "김치찌개")
    assert video["playback_url"] == f"https://cdn/hls/{video_id}/index.m3u8"
    assert video["thumbnail_url"] == f"https://cdn/{names[1]}"
    assert video["tracks"] == {"description": "queued", "captions": "queued"}
    assert (video["duration_ms"], video["has_audio"]) == (60000, True)

    # 공개를 누르기 전에는 시청자에게 보이지 않아요.
    seen = "SELECT count(*) FROM videos WHERE status = 'published' AND video_id = %s"
    assert db.execute(seen, [video_id]).fetchone() == (0,)
    res = client.patch(f"{URL}/{video_id}", json={"title": "된장찌개"}, headers=who)
    assert (res.json()["title"], res.json()["category"]) == ("된장찌개", "요리")
    video = client.post(f"{URL}/{video_id}/publish", headers=who).json()
    assert video["status"] == "published"
    assert video["reviewed_at"] == video["published_at"] is not None
    # 두 번 눌러도 공개한 시각은 그대로예요.
    again = client.post(f"{URL}/{video_id}/publish", headers=who).json()
    assert again["published_at"] == video["published_at"]
    for stub in aws.values():
        stub.assert_no_pending_responses()


def test_only_the_owner_can_see_and_change(db, aws):  # noqa: F811
    video_id = upload(aws, member(1))
    other = member(2)
    for method, path in [
        ("GET", ""), ("PATCH", ""), ("POST", "/uploaded"), ("POST", "/publish"),
    ]:  # fmt: skip
        url = f"{URL}/{video_id}{path}"
        body = {"title": "x"} if method == "PATCH" else None
        assert error(client.request(method, url, json=body, headers=other)) == (
            404,
            "video_not_found",
        )
        assert client.request(method, url, json=body).status_code == 401
    assert client.get(URL, headers=other).json()["items"] == []
    items = client.get(URL, headers=member(1)).json()["items"]
    assert [v["video_id"] for v in items] == [video_id]
    assert "raw_key" not in items[0] and "convert_job" not in items[0]


def test_five_a_day(db, aws):  # noqa: F811
    who = member(1)
    codes = [client.post(URL, json=NEW, headers=who).status_code for _ in range(6)]
    assert codes == [201] * 5 + [429]
    assert client.post(URL, json=NEW, headers=member(2)).status_code == 201
    db.execute("UPDATE videos SET created_at = now() - interval '25 hours'")
    assert client.post(URL, json=NEW, headers=who).status_code == 201


@pytest.mark.parametrize(
    "change",
    [
        {"title": "  "},
        {"title": "가" * 101},
        {"title": "a\0"},
        {"category": "없는 분류"},
        {"size_bytes": 0},
        {"size_bytes": router.MAX_BYTES + 1},
        {"tags": ["x"] * 21},
    ],
)
def test_wrong_input_is_422(db, aws, change):  # noqa: F811
    res = client.post(URL, json=NEW | change, headers=member(1))
    assert error(res) == (422, "invalid_request")


def test_upload_address_goes_straight_to_seoul(db, aws, monkeypatch):  # noqa: F811
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "x")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "x")
    monkeypatch.setattr(router, "aws", REAL_AWS)
    body = client.post(URL, json=NEW, headers=member(1)).json()
    assert body["url"] == "https://s3.ap-northeast-2.amazonaws.com/bucket"
    assert body["fields"]["key"] == f"raw/upload/{body['video_id']}"


def test_missing_file_and_early_publish(db, aws):  # noqa: F811
    who = member(1)
    video_id = client.post(URL, json=NEW, headers=who).json()["video_id"]
    aws["s3"].add_client_error("head_object", "403", http_status_code=403)
    res = client.post(f"{URL}/{video_id}/uploaded", headers=who)
    assert error(res) == (409, "file_missing")
    res = client.post(f"{URL}/{video_id}/publish", headers=who)
    assert error(res) == (409, "not_ready")


@pytest.mark.parametrize(
    "info, reason",
    [
        ({"ProbeResults": []}, "읽을 수 없는"),
        (probe(seconds=1801.0), "30분보다"),
    ],
)
def test_bad_files_are_not_converted(db, aws, info, reason):  # noqa: F811
    who = member(1)
    video_id = upload(aws, who)
    aws["mediaconvert"].add_response("probe", info)
    convert.check()  # create_job을 부르면 준비한 응답이 없어서 실패해요
    video = mine(who, video_id)
    assert video["status"] == "failed" and reason in video["fail_reason"]


def test_daily_limit_and_job_error(db, aws, monkeypatch):  # noqa: F811
    who = member(1)
    first, second = upload(aws, who), upload(aws, who)
    monkeypatch.setattr(convert, "MAX_DAY_MS", 100_000)
    aws["mediaconvert"].add_response("probe", probe())
    aws["mediaconvert"].add_response("create_job", job("SUBMITTED"))
    aws["mediaconvert"].add_response("probe", probe())
    convert.check()
    assert "오늘 변환할 수 있는" in mine(who, second)["fail_reason"]
    aws["mediaconvert"].add_response("get_job", job("ERROR"))
    convert.check()
    assert mine(who, first)["status"] == "failed"


def test_aws_trouble_is_retried(db, aws):  # noqa: F811
    who = member(1)
    video_id = upload(aws, who)
    aws["mediaconvert"].add_client_error("probe", "TooManyRequestsException")
    convert.check()
    assert mine(who, video_id)["status"] == "processing"
    convert_all(aws, probe(audio=False))
    assert mine(who, video_id)["has_audio"] is False


def test_abandoned_upload_fails(db, aws):  # noqa: F811
    who = member(1)
    video_id = client.post(URL, json=NEW, headers=who).json()["video_id"]
    db.execute("UPDATE videos SET created_at = now() - interval '4 hours'")
    convert.check()
    assert "끝나지 않았습니다" in mine(who, video_id)["fail_reason"]
    assert db.execute("SELECT status FROM videos WHERE video_id='a'").fetchone() == (
        "published",
    )


def heights(info):
    made = convert.job_settings("v_1", "s3://b/x", convert.read_info(info))
    outputs = made["OutputGroups"][0]["Outputs"]
    return [o["VideoDescription"]["Height"] for o in outputs if "VideoDescription" in o]


def test_sizes_never_grow():
    assert heights(probe()) == [360, 720, 1080]
    assert heights(probe(width=1080, height=1920)) == [360, 720, 1080]  # 세로 영상
    assert heights(probe(width=3840, height=2160)) == [360, 720, 1080]
    assert heights(probe(width=1280, height=720)) == [360, 720]
    assert heights(probe(width=854, height=481)) == [360, 480]
    assert heights(probe(width=320, height=240)) == [240]


def test_sound_is_marked_korean():
    made = convert.job_settings("v_1", "s3://b/x", convert.read_info(probe()))
    sound = made["OutputGroups"][0]["Outputs"][-1]["AudioDescriptions"][0]
    assert sound["LanguageCode"] == "KOR"
    assert sound["LanguageCodeControl"] == "USE_CONFIGURED"  # 파일에 적힌 언어를 무시


def test_no_sound_output_without_audio_and_30_frames():
    quiet = convert.read_info(probe(audio=False, fps=60))
    text = json.dumps(convert.job_settings("v_1", "s3://b/x", quiet))
    assert "Audio" not in text and '"FramerateNumerator": 30' in text


def listed(aws, folder, *names):
    """이 폴더에 이런 파일이 있다고 답해요. 지울 때 보낼 키를 돌려줘요."""
    found = {"Contents": [{"Key": folder + name} for name in names]}
    where = {"Bucket": "bucket", "Prefix": folder}
    aws["s3"].add_response("list_objects_v2", found, where)
    return [folder + name for name in names]


def will_delete(aws, keys, answer=None):
    objects = {"Objects": [{"Key": key} for key in keys], "Quiet": True}
    body = {"Bucket": "bucket", "Delete": objects}
    aws["s3"].add_response("delete_objects", answer or {}, body)


def will_clear(aws, *paths):
    batch = {
        "Paths": {"Quantity": len(paths), "Items": list(paths)},
        "CallerReference": ANY,
    }
    sent = {"DistributionId": CDN["video"], "InvalidationBatch": batch}
    aws["cloudfront"].add_response("create_invalidation", {}, sent)


def set_ready(db, video_id):  # noqa: F811
    db.execute(
        """UPDATE videos SET status = 'published', published_at = now(),
               duration_ms = 60000, has_audio = true, thumbnail_url = 't',
               playback_url = 'p' WHERE video_id = %s""",
        [video_id],
    )


def test_delete_my_video(db, aws):  # noqa: F811
    who = member(1)
    video_id = upload(aws, who)
    url = f"{URL}/{video_id}"
    convert_all(aws, probe())
    assert error(client.delete(url, headers=who)) == (409, "still_converting")
    set_ready(db, video_id)
    raw, folder = f"raw/upload/{video_id}", f"hls/{video_id}/"

    # 파일을 못 지우면 영상도 그대로예요.
    keys = [raw, *listed(aws, folder, "index.m3u8")]
    will_delete(aws, keys, {"Errors": [{"Key": raw, "Code": "AccessDenied"}]})
    assert client.delete(url, headers=who).status_code == 500
    # 남은 사본을 못 지워도 그대로예요.
    keys = [raw, *listed(aws, folder, "index.m3u8")]
    will_delete(aws, keys)
    aws["cloudfront"].add_client_error(
        "create_invalidation", "TooManyInvalidationsInProgress"
    )
    assert error(client.delete(url, headers=who)) == (503, "service_unavailable")
    assert mine(who, video_id)["status"] == "published"

    keys = [raw, *listed(aws, folder)]
    will_delete(aws, keys)
    will_clear(aws, f"/{folder}*")
    assert client.delete(url, headers=who).status_code == 204
    assert error(client.delete(url, headers=who)) == (404, "video_not_found")
    assert client.get(URL, headers=who).json()["items"] == []
    for stub in aws.values():
        stub.assert_no_pending_responses()


def test_deleting_does_not_reset_the_daily_limits(db, aws):  # noqa: F811
    who = member(1)
    video_id = upload(aws, who)
    convert_all(aws, probe(seconds=1800))
    set_ready(db, video_id)
    db.execute("UPDATE videos SET duration_ms = %s", [convert.MAX_DAY_MS - 1000])
    will_delete(aws, [f"raw/upload/{video_id}", *listed(aws, f"hls/{video_id}/")])
    will_clear(aws, f"/hls/{video_id}/*")
    assert client.delete(f"{URL}/{video_id}", headers=who).status_code == 204
    # 변환한 길이는 서비스 전체에서 세요.
    other = member(2)
    late = upload(aws, other)
    aws["mediaconvert"].add_response("probe", probe())
    convert.check()
    assert "오늘 변환할 수 있는 양" in mine(other, late)["fail_reason"]
    # 올린 개수는 사람마다 세요.
    codes = [client.post(URL, json=NEW, headers=who).status_code for _ in range(5)]
    assert codes == [201] * 4 + [429]


def test_delete_a_replay_with_its_live_pieces(db, aws):  # noqa: F811
    who = member(1)
    video_id = client.post(URL, json=NEW, headers=who).json()["video_id"]
    db.execute("UPDATE videos SET raw_key = NULL WHERE video_id = %s", [video_id])
    set_ready(db, video_id)
    live = f"hls/live/l{video_id[1:]}/"
    keys = [f"raw/upload/{video_id}", *listed(aws, f"hls/{video_id}/", "000000.ts")]
    will_delete(aws, keys + listed(aws, live, "000000.ts", "thumb-1.jpg"))
    will_clear(aws, f"/hls/{video_id}/*", f"/{live}*")
    assert client.delete(f"{URL}/{video_id}", headers=who).status_code == 204
    aws["s3"].assert_no_pending_responses()
