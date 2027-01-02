"""python -m pytest test_live.py — S3 없이 이어받기, 버퍼, 끊김, 이름 검사를 확인해요."""

import io
import os
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import UTC, datetime
from threading import Event
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest
from botocore.exceptions import ClientError

os.environ.setdefault("BUCKET", "test")
import live
import measure_delay
import mpegts


class FakeS3:
    def __init__(self):
        self.saved, self.down, self.ad_down, self.calls = {}, False, False, []

    def head_object(self, Bucket, Key, missing="403"):
        self.calls.append(Key.rsplit("/")[-1])
        if self.ad_down and "ad.m3u8" in Key:
            raise OSError
        if Key not in self.saved:
            raise ClientError({"Error": {"Code": missing}}, "HeadObject")
        body, meta, at = self.saved[Key]
        return {"Metadata": meta, "ETag": str(id(self.saved[Key])), "LastModified": at}

    def get_object(self, Bucket, Key):
        found = self.head_object(Bucket, Key, "AccessDenied")
        return found | {"Body": io.BytesIO(self.saved[Key][0])}

    def put_object(self, Key, Body, Metadata, IfNoneMatch=None, IfMatch=None, **_):
        if self.down:
            raise OSError
        if IfNoneMatch and Key in self.saved or IfMatch and IfMatch != str(id(self.saved[Key])):
            raise ClientError({"Error": {"Code": "PreconditionFailed"}}, "PutObject")
        self.saved[Key] = (Body, Metadata, datetime.fromtimestamp(live.time.time(), UTC))

    def get_paginator(self, _):
        return self

    def paginate(self, Bucket, Prefix):
        return [{"Contents": [{"Key": k} for k in self.saved if k.startswith(Prefix)]}]


def packet(pts, picture):
    """화면 하나가 든 MPEG-TS 패킷 (PCR, PTS, DTS 포함)."""
    clock = (pts >> 1).to_bytes(4, "big") + bytes([(pts & 1) << 7 | 0x7E, 0])
    head = b"\x47\x41\x00\x30" + bytes([7, 0x10]) + clock
    times = bytearray(b"\x31\0\0\0\0\x11\0\0\0\0")
    mpegts.set_time(times, 0, pts)
    mpegts.set_time(times, 5, pts)
    body = b"\0\0\1\xe0\0\0\x80\xc0\x0a" + bytes(times) + picture.encode()
    return (head + body).ljust(188, b"\xff")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """두 서버가 같은 방송을 받는 모습. 메인 서버의 시각은 5초(450000) 늦게 시작해요."""
    now, s3 = [1000.0], FakeS3()
    monkeypatch.setattr(live.time, "time", lambda: now[0])
    monkeypatch.setattr(live, "AD_JOBS", SimpleNamespace(submit=lambda f, n: f(n)))
    servers = {"live": (live.Stream(s3, "a"), 0, 0), "main": (live.Stream(s3, "a"), 3, 450000)}

    def send(k, *names, cut=0):
        for name in names:
            stream, _, late = servers[name]
            folder = tmp_path / name
            folder.mkdir(exist_ok=True)
            length = cut or 2.0
            file = folder / f"{int(now[0])}-000000.ts"
            file.write_bytes(packet(900000 + k * 180000 - late, f"화면{k}"))
            if not cut:  # 온전한 조각 뒤에는 다음 조각이 바로 시작돼요.
                (folder / f"{int(now[0]) + 2}-000000.ts").touch()
            stream.pending.append(live.read(f"seg live/a {file} {length}")[1])
            stream.last = now[0]

    def run(seconds, *names):
        for _ in range(int(seconds * 2)):
            now[0] += 0.5
            for name in names:
                monkeypatch.setattr(live, "WAIT", servers[name][1])
                servers[name][0].tick()

    def pictures():
        return [v[1]["picture"] for k, v in sorted(s3.saved.items()) if k.endswith(".ts")]

    def text():
        return s3.saved.get("hls/live/a/index.m3u8", (b"",))[0].decode()

    return SimpleNamespace(s3=s3, send=send, run=run, text=text, pictures=pictures, servers=servers)


def names(text):
    return re.findall(r"^(\d+)\.ts$", text, re.M)


def test_main_fills_when_live_dies_and_live_comes_back(world):
    for k in range(30):
        alive = ["main"] if 8 <= k < 18 else ["live", "main"]
        if k == 18:  # 라이브 서버가 새로 켜진 것처럼 아무것도 모르는 상태로 돌아와요.
            world.servers["live"] = (live.Stream(world.s3, "a"), 0, 777)
        world.send(k, *alive)
        world.run(2, *alive)
    world.run(40, "live", "main")
    # 빠지거나 겹친 조각이 없고, 끊김 표시도 없어요.
    assert len(set(world.pictures())) == len(world.pictures()) == 30
    assert names(world.text()) == [f"{n:06}" for n in range(30)]
    assert "#EXT-X-DISCONTINUITY\n" not in world.text() and "GAP" not in world.text()
    assert world.text().endswith("#EXT-X-ENDLIST\n")
    # 누가 올렸든 시각은 2초씩 이어져요.
    bodies = [v[0] for k, v in sorted(world.s3.saved.items()) if k.endswith(".ts")]
    times = [mpegts.first_picture(b)[0] for b in bodies]
    assert {b - a for a, b in zip(times, times[1:])} == {180000}


@pytest.mark.parametrize("cut", [0.4, 1.4])  # 0.5초보다 짧은 조각도 잘린 것으로 봐야 해요.
def test_piece_cut_by_shutdown_is_not_used(world, cut):
    world.send(0, "live", "main")
    world.run(2, "live", "main")
    world.send(1, "live", cut=cut)  # 라이브 서버가 정상 종료되면서 마지막 조각을 잘라요.
    world.send(1, "main")
    world.run(2, "live", "main")
    world.send(2, "main", cut=1.4)  # 방송이 끝날 때의 마지막 조각은 원래 짧아요.
    world.run(10, "live", "main")
    lengths = [v[1]["duration"] for k, v in sorted(world.s3.saved.items()) if k.endswith(".ts")]
    assert lengths == ["2.0", "2.0", "1.4"]


def test_playlist_waits_for_the_buffer(world):
    for k in range(3):
        world.send(k, "live")
        world.run(2, "live")
    world.run(live.DELAY - 3, "live")
    assert world.text() == ""  # 세 번째 조각이 버퍼를 채울 때까지 공개하지 않아요.
    world.run(3, "live")
    assert names(world.text()) == ["000000", "000001", "000002"]
    assert "ENDLIST" not in world.text()


def test_window_moves_while_live(world):
    for k in range(30):
        world.send(k, "live", "main")
        world.run(2, "live", "main")
    assert len(names(world.text())) == live.WINDOW


def test_main_starts_earlier_than_live(world):
    world.send(0, "main")
    world.run(2, "live", "main")
    for k in range(1, 8):
        world.send(k, "live", "main")
        world.run(2, "live", "main")
    world.run(10, "live", "main")
    assert len(set(world.pictures())) == len(world.pictures()) >= 7


def test_main_alone_is_enough(world):
    for k in range(5):
        world.send(k, "main")
        world.run(2, "main")
    world.run(60, "main")
    assert len(names(world.text())) == 5 and "ENDLIST" in world.text()


def test_reconnect_marks_one_break(world):
    for k in (0, 1, 2, 50, 51, 52):
        if k == 50:
            for name in ("live", "main"):
                world.servers[name][0].pending.append(None)
        world.send(k, "live", "main")
        world.run(2, "live", "main")
    world.run(60, "live", "main")
    assert len(names(world.text())) == 6
    assert world.text().count("#EXT-X-DISCONTINUITY\n") == 1


def test_piece_nobody_could_save_is_a_gap(world):
    for k in range(4):
        world.s3.down = k == 1
        world.send(k, "live")
        world.run(live.DELAY, "live")
    assert world.text().count("#EXT-X-GAP") == 1 and names(world.text())[1] == "000001"


@pytest.mark.parametrize("delay", [0, 3, 20])
@pytest.mark.parametrize("servers", [["live"], ["live", "main"]])
def test_short_buffer_keeps_every_piece(world, monkeypatch, delay, servers):
    monkeypatch.setattr(live, "DELAY", float(delay))
    for k in range(20):
        world.s3.down = 5 <= k < 10  # S3가 10초 동안 저장하지 못해요.
        world.send(k, *servers)
        for _ in range(4):
            with suppress(OSError):  # 재생목록을 못 쓰면 run()이 받아서 다시 해요.
                world.run(0.5, *servers)
        assert "GAP" not in world.text()
    # 돌아온 뒤에는 밀린 것까지 올려서 원래 지연으로 돌아와요.
    assert int(names(world.text())[-1]) >= 18 - delay / 2
    world.run(60, *servers)
    assert names(world.text()) == [f"{n:06}" for n in range(20)]
    assert len(set(world.pictures())) == 20


def test_server_without_input_does_not_end_the_broadcast(world):
    for k in range(25):
        world.send(k, *(["live", "main"] if k < 3 else ["main"]))
        world.run(2, "live", "main")
    assert "ENDLIST" not in world.text()


def test_same_still_picture_keeps_the_order(world):
    for k in range(8):
        world.send(0, "main")
        world.run(2, "main")
    world.run(10, "main")
    assert len(world.pictures()) == 8


@pytest.fixture
def api(world, monkeypatch):
    """송출 키를 확인하는 우리 API 흉내. 방송이 끝나면 다음 번호를 줘요."""
    calls = SimpleNamespace(down=False, refused=False, ended=[], beats=[], live="l_1")

    def ask(hook, **body):
        assert body["key"] == "secret"
        if calls.down:
            raise OSError
        if calls.refused:
            raise HTTPError("", 403, "", {}, None)
        if hook == "end":
            calls.ended.append(body["live_id"])
            calls.live = "l_2"
        if hook == "beat":
            calls.beats.append((body["live_id"], body["shown"]))
        return {"live_id": calls.live}

    monkeypatch.setattr(live, "API", "http://api")
    monkeypatch.setattr(live, "ask", ask)
    monkeypatch.setattr(live, "HOOKS", SimpleNamespace(submit=lambda f, **body: f(**body)))
    for name, (_, *rest) in world.servers.items():
        world.servers[name] = (live.Stream(world.s3, "secret"), *rest)
        world.servers[name][0].pending.append(None)
    return calls


def test_key_is_never_in_an_address(world, api):
    for k in range(20):
        world.send(k, "live", "main")
        world.run(2, "live", "main")
        if k == 5:
            assert set(api.beats) == {("l_1", False)}
    assert ("l_1", True) in api.beats
    world.run(60, "live", "main")
    assert set(api.ended) == {"l_1"}
    world.servers["live"][0].pending.append(None)  # 한참 뒤에 다시 시작하면 새 방송이에요.
    world.send(20, "live")
    world.run(2, "live")
    assert {k.split("/")[2] for k in world.s3.saved} == {"l_1", "l_2"}


def test_broadcast_goes_on_while_api_is_down(world, api):
    for k in range(20):
        api.down = k > 2
        if k == 10:  # 방송하는 사람의 인터넷이 잠깐 끊겼어요.
            world.servers["live"][0].pending.append(None)
        world.send(k, "live")
        world.run(2, "live")
    assert len(world.pictures()) == 20
    world.run(25, "live")
    with pytest.raises(OSError):  # 끝났다는 것을 알릴 때까지 다시 해 봐요.
        world.run(20, "live")
    api.down = False
    world.run(1, "live")
    assert api.ended == ["l_1"]


def test_refused_key_uploads_nothing(world, api):
    api.refused = True
    world.send(0, "live")
    world.run(5, "live")
    assert not world.s3.saved


def test_key_changed_while_live_still_ends(world, api):
    for k in range(5):
        world.send(k, "live")
        world.run(2, "live")
    api.refused = True  # 방송 중에 키를 새로 만들거나 탈퇴했어요.
    world.run(60, "live")
    stream = world.servers["live"][0]
    assert (stream.id, stream.last) == (None, None)  # 끝난 뒤 API와 S3를 계속 부르지 않아요.
    assert "#EXT-X-ENDLIST" in world.s3.saved["hls/live/l_1/index.m3u8"][0].decode()


def test_unseen_broadcast_is_never_shown(world, api):
    for k in range(2):  # 조각이 3개보다 적으면 목록에 나오지 않아요.
        world.send(k, "live")
        world.run(2, "live")
    world.run(25, "live")
    api.down, failed = True, 0
    while failed < 2:  # 끝을 두 번 알리지 못한 뒤에 API가 돌아와요.
        try:
            world.run(0.5, "live")
        except OSError:
            failed += 1
    api.down = False
    world.run(5, "live")
    assert api.ended == ["l_1"]
    assert ("l_1", True) not in api.beats


AD, INDEX = "hls/live/a/ad.m3u8", "hls/live/a/index.m3u8"


def make(world, *numbers):
    """해설을 만드는 프로그램 흉내. ad.json과 해설이 든 조각을 올려요."""
    for file in ("ad.json", *(f"{n:06}-ad.ts" for n in numbers)):
        world.s3.put_object(f"hls/live/a/{file}", b"ad", {})


def ads(world):
    """해설용 재생목록에 나온 {번호: 해설이 든 조각인지}."""
    text = world.s3.saved.get(AD, (b"",))[0].decode()
    return {int(n): bool(ad) for n, ad in re.findall(r"^(\d+)(-ad)?\.ts$", text, re.M)}


def broadcast(world, numbers, *servers, each=lambda k: None):
    for k in numbers:
        world.send(k, *servers)
        each(k)
        world.run(2, *servers)


def test_no_worker_no_ad_playlist(world):
    broadcast(world, range(20), "live", "main")
    world.run(60, "live", "main")
    assert "ENDLIST" in world.text() and AD not in world.s3.saved


def test_ad_piece_is_used_and_late_one_is_not(world):
    seen = {}

    def each(k):
        if k in (2, 5, 6):
            make(world, k)
        if k == 25:
            make(world, 13)  # 13번은 원래 조각으로 이미 나갔어요.
        for n, ad in ads(world).items():
            assert seen.setdefault(n, ad) == ad

    broadcast(world, range(30), "live", "main", each=each)
    assert len(ads(world)) == live.WINDOW and 13 in ads(world)
    world.run(60, "live", "main")
    assert [n for n, ad in ads(world).items() if ad] == [2, 5, 6]
    # 이름 말고는 원래 재생목록과 같아요.
    assert world.s3.saved[AD][0].decode().replace("-ad", "") == world.text()
    assert "ENDLIST" in world.text() and len(names(world.text())) == 30


def test_worker_starts_in_the_middle(world):
    broadcast(world, range(20), "live", each=lambda k: k == 15 and make(world, 4, 8))
    # 처음 나가는 번호는 늦게 올라온 것도 쓸 수 있어요.
    assert ads(world)[4] and ads(world)[8]


@pytest.mark.parametrize("alive", ["live", "main"])
def test_restarted_server_keeps_published_names(world, alive):
    def each(k):
        if k == 1:
            make(world, 1)
        if k == 14:
            make(world, 2)  # 늦었어요.

    broadcast(world, range(30), "live", each=each)
    assert min(ads(world)) > 2
    world.servers["live"] = (live.Stream(world.s3, "a"), 0, 777)
    broadcast(world, range(30, 40), alive)
    world.run(60, alive)
    # 새로 켜진 서버는 1, 2번이 나가는 것을 못 봐서, 올라온 시각으로 알아내요.
    assert [n for n, ad in ads(world).items() if ad] == [1]
    assert len(ads(world)) == 40


def test_two_servers_writing_at_once_agree(world, monkeypatch):
    make(world)
    broadcast(world, range(15), "live", "main")
    live_server, main = (world.servers[name][0] for name in ("live", "main"))
    n, put = max(ads(world)) + 1, world.s3.put_object

    def slow(Key, *a, **k):  # 라이브 서버가 쓰기 직전에 조각이 올라오고 메인 서버가 먼저 써요.
        monkeypatch.setattr(world.s3, "put_object", put)
        make(world, n)
        main.publish(n, ad=True)
        put(Key, *a, **k)

    monkeypatch.setattr(world.s3, "put_object", slow)
    live_server.publish(n, ad=True)
    assert ads(world)[n]
    live_server.publish(n + 1, ad=True)
    assert ads(world)[n] and not ads(world)[n + 1]


@pytest.mark.parametrize("delay", [10, 40])
def test_ad_playlist_has_its_own_buffer(world, monkeypatch, delay):
    monkeypatch.setattr(live, "AD_DELAY", float(delay))
    make(world)
    broadcast(world, range(30), "live", "main")
    gap = max(ads(world)) - int(names(world.text())[-1])
    assert gap == (live.DELAY - delay) / 2
    world.run(10, "live", "main")
    make(world, 29)
    world.run(26, "live", "main")
    if delay == 40:  # 해설용이 다 나갈 때까지 끝내지 않아요.
        assert "ENDLIST" not in world.text()
    world.run(20, "live", "main")
    for key in (AD, INDEX):
        assert world.s3.saved[key][0].endswith(b"#EXT-X-ENDLIST\n")
    assert len(ads(world)) == 30 and ads(world)[29] == (delay == 40)


def test_ad_failure_does_not_touch_the_original(world):
    make(world, 3)
    world.s3.ad_down = True
    broadcast(world, range(20), "live")
    assert names(world.text())[-1] == "000010" and AD not in world.s3.saved
    with pytest.raises(OSError):  # 끝 표시를 쓸 때까지 다시 해 봐요.
        world.run(60, "live")
    assert "ENDLIST" in world.text()
    world.s3.ad_down = False
    world.run(1, "live")
    assert ads(world)[3] and b"ENDLIST" in world.s3.saved[AD][0]


def test_slow_ad_does_not_delay_the_original(world, monkeypatch):
    go, get = Event(), world.s3.get_object
    monkeypatch.setattr(world.s3, "get_object", lambda **k: go.wait(10) and get(**k))
    with ThreadPoolExecutor(1) as jobs:
        monkeypatch.setattr(live, "AD_JOBS", jobs)
        broadcast(world, range(20), "live", each=lambda k: k == 12 and make(world, 3))
        assert names(world.text())[-1] == "000010" and AD not in world.s3.saved
        world.servers["live"][0].use("b")  # 쓰는 동안 새 방송이 시작돼도 예전 방송에 써요.
        go.set()
    assert AD in world.s3.saved and "hls/live/b/ad.m3u8" not in world.s3.saved


def test_ad_asks_little(world):
    make(world)
    broadcast(world, range(20), "live")
    world.s3.calls.clear()
    broadcast(world, range(20, 30), "live")
    asked = [c for c in world.s3.calls if "ad" in c]
    assert asked == [f for n in range(11, 21) for f in ("ad.m3u8", f"{n:06}-ad.ts")]


def test_ad_pieces_are_not_counted(world):
    broadcast(world, range(3), "live")
    make(world, 0, 1, 7)
    assert world.servers["live"][0].stored() == [0, 1, 2]


def test_time_wraps_around():
    moved = mpegts.move_time(packet(mpegts.WRAP - 1, "끝"), 180001)
    assert mpegts.first_picture(moved)[0] == 180000


def test_bad_names_are_ignored():
    for line in ("start live/../raw", "start other/a", "start live/a/b", "", "seg", "bye live/a"):
        assert live.read(line) is None


def test_clock_picture_holds_the_time():
    ms = 1798542186789
    row = measure_delay.frame(ms)[:64]
    bits = "".join("1" if cell else "0" for cell in row)
    assert int(bits[:32], 2) == ms % 2**32
    assert all(a != b for a, b in zip(bits[:32], bits[32:]))
