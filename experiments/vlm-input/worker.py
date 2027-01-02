"""켜 두면 새 방송을 스스로 찾아 해설을 넣는다. 한 번에 방송 하나만 맡고, 기다리는 동안 모델을 미리 켜 둔다.

사용법: python worker.py --channel 채널번호 [--channel 다른번호] [--hours 3]
환경변수: API(예: https://audivia.cloud/api/v1), BUCKET
방송 화면과 말이 구글로 가고 돈이 들기 때문에, 적어 준 채널의 방송만 맡는다.
"""

import argparse
import json
import os
import re
import shutil
import signal
import socket
import sys
import threading
import time
import traceback
from collections import Counter
from contextlib import contextmanager
from http.client import HTTPException
from urllib.request import urlopen

import voice
from common import DATA, HERE
from custom import Customs, check
from jobs import Refused
from onair import Onair, Store, prepare, read_script, settings

LOOK = 5.0  # 새 방송이 있는지 묻는 간격
TRIES = 3  # 모델이 이만큼 이어서 켜지지 않으면 그만둔다
AGAIN, LONGEST = 10.0, 600.0  # 실패한 방송을 다시 맡을 때까지. 실패할 때마다 두 배로 늘린다
CHECK = 10.0  # 맡은 방송이 아직 목록에 있는지 보는 간격
MISSING = (OSError, HTTPException, ValueError, KeyError, TypeError)  # 사이트의 답을 받지 못했을 때 나는 오류
TITLE = "워커"  # 결과 폴더 이름의 앞부분. 갑자기 꺼졌을 때 남은 그림을 다음에 켤 때 지운다
ALONE = 8835  # 이 PC에서 워커가 둘 켜지지 않게 잡아 두는 포트


def lives(api):
    """지금 시청자에게 보이는 방송. 먼저 시작한 것부터 [(방송 id, 채널 번호, 채널 이름)]."""
    with urlopen(f"{api}/lives", timeout=5) as got:
        rows = json.loads(got.read())["items"]
    rows = sorted(rows, key=lambda r: r["started_at"])
    return [(r["live_id"], r["channel"].get("id"), r["channel"]["name"]) for r in rows if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", r["live_id"])]


def detection(api, live_id):
    """스트리머가 방송 화면에서 정한 탐지 영역. 정하지 않았으면 None."""
    with urlopen(f"{api}/lives/{live_id}/detection", timeout=5) as got:
        one = json.loads(got.read())["detection"]
    try:
        return one and check({**one, "name": "스트리머"})
    except Refused as why:
        raise ValueError(str(why)) from None


class Budget:
    """하루에 해설을 만드는 시간의 한도. 워커를 껐다 켜도 이어 센다."""

    def __init__(self, hours, file):
        self.most, self.file, self.saved = hours * 3600, file, 0.0
        try:
            kept = json.loads(file.read_text(encoding="utf-8"))
            self.day, self.used = str(kept["day"]), float(kept["used"])
        except FileNotFoundError:
            self.day, self.used = "", 0.0
        except (OSError, ValueError, KeyError, TypeError):
            raise SystemExit(f"{file}을 읽지 못했습니다. 오늘 쓴 시간을 알 수 없어 켜지 않습니다. 파일을 지우면 0부터 셉니다.") from None
        self.turn()

    def turn(self):
        today = time.strftime("%Y-%m-%d")
        if self.day != today:
            self.day, self.used = today, 0.0

    def left(self):
        self.turn()
        return self.used < self.most

    def spend(self, seconds):
        """쓴 시간을 더하고, 그만둘 까닭을 돌려준다. 비었으면 더 써도 된다."""
        self.turn()
        self.used += seconds
        if time.monotonic() - self.saved > 10 or not self.left():
            self.save()
        return "" if self.left() else "오늘 쓸 시간을 다 씀"

    def save(self):
        part = self.file.with_name(self.file.name + ".part")
        part.write_text(json.dumps({"day": self.day, "used": round(self.used)}), encoding="utf-8")
        self.saved = time.monotonic()
        for left in reversed(range(10)):
            try:
                return part.replace(self.file)
            except PermissionError:  # 다른 프로그램이 마침 읽는 중이다. 못 바꿔도 세던 값은 그대로 두고 다음에 다시 적는다
                if left:
                    time.sleep(0.02)
        print("worker.json을 적지 못함", flush=True)


class Worker:
    def __init__(self, find, wanted, take, warm, budget, keep=False, areas=None):
        """find(): 방송 목록. wanted: 맡을 채널 번호. 이름은 누구나 똑같이 지을 수 있어 번호로 가린다. take(방송 id, 채널 이름, 미리 켠 것): Onair. warm(): 미리 켠 (폴더, Feed). areas(방송 id, 채널 이름): 쓸 탐지 영역."""
        self.find, self.wanted, self.take, self.warm, self.budget, self.keep = find, wanted, take, warm, budget, keep
        self.areas = areas or (lambda live_id, channel: None)
        self.ready, self.failed, self.broken, self.said = None, Counter(), 0, ""
        self.gone = threading.Event()  # 맡은 방송이 사이트에서 끝났다
        self.awake = False  # 모델이 한 번은 켜졌다
        self.rest = {}  # 실패한 방송을 다시 맡아도 되는 때

    def say(self, text):
        """같은 말은 이어서 되풀이하지 않는다."""
        if text != self.said:
            print(time.strftime("%H:%M:%S ") + text, flush=True)
        self.said = text

    def go(self):
        try:
            while True:
                self.step()
        finally:
            if self.ready:
                self.drop()
            self.budget.save()

    def drop(self):
        folder, feed = self.ready
        self.ready = None
        feed.close()
        shutil.rmtree(folder, ignore_errors=True)

    def step(self):
        if self.ready and self.ready[1].over.is_set():  # 기다리는 동안 모델이 죽었다
            self.broken += 1
            self.drop()
            if self.broken >= TRIES:
                raise SystemExit("모델이 켜지지 않아 멈춥니다.")
        if self.ready and self.ready[1].ready.is_set():
            self.broken = 0
            if not self.awake:
                self.awake = True
                self.say("모델이 준비됐습니다.")  # infra/narration/narration.sh가 이 말을 기다린다
        if not self.budget.left():
            self.say("오늘 쓸 시간을 다 써서 내일까지 쉽니다.")
            if self.ready:
                self.drop()
            return time.sleep(LOOK)
        if not self.ready:
            self.ready = self.warm()
        try:
            rows = self.find()
        except MISSING as why:
            self.say(f"방송 목록을 받지 못함: {type(why).__name__}")
            return time.sleep(LOOK)
        if self.wanted is not None and any(channel is None for _, channel, _ in rows):
            self.say("방송 목록에 채널 번호가 없어 맡지 않습니다. 사이트의 서버를 새로 올려야 합니다.")
            return time.sleep(LOOK)
        rows = [r for r in rows if (self.wanted is None or r[1] in self.wanted) and self.rest.get(r[0], 0) <= time.monotonic()]
        if not rows:
            self.say("새 방송을 기다립니다.")
            return time.sleep(LOOK)
        live_id, _, channel = rows[0]
        self.say(f"{live_id}를 맡습니다." + (f" 다른 방송 {len(rows) - 1}개에는 해설이 없습니다." if rows[1:] else ""))
        self.serve(live_id, channel)

    def serve(self, live_id, channel):
        one = None
        try:
            one = self.take(live_id, channel, self.ready)
            with self.watching(live_id, channel, one):
                one.go()
            if one.folders:
                self.failed.pop(live_id, None)
            self.pause(live_id)  # 끝났는데 목록에 남아 있는 방송이 다른 방송을 막지 않게 한다
        except (SystemExit, Exception) as why:  # 방송 하나 때문에 워커가 멈추면 안 된다
            wait = self.pause(live_id)
            self.say(f"{live_id}에서 멈춤, {wait:.0f}초 뒤에 다시 맡음: {why or type(why).__name__}")
            if not isinstance(why, SystemExit):
                traceback.print_exc()
        finally:
            if one and one.warm is None:
                self.ready = None  # 방송에 썼다
            if one and not self.keep:
                for folder in one.folders:
                    clean(folder)


    def pause(self, live_id):
        wait = min(LONGEST, AGAIN * 2 ** min(self.failed[live_id], 10))
        self.failed[live_id] += 1
        self.rest[live_id] = time.monotonic() + wait
        return wait

    def spend(self, seconds):
        return "사이트에서 끝난 방송" if self.gone.is_set() else self.budget.spend(seconds)

    def follow(self, live_id, channel, one):
        try:
            areas = self.areas(live_id, channel)
        except (*MISSING, Refused) as why:
            return self.say(f"탐지 영역을 받지 못함: {type(why).__name__}")
        if areas != one.custom:
            one.change(areas)
            self.said = ""  # 칸 수가 같아도 바꿀 때마다 적는다
            self.say("탐지 영역을 바꿈: " + (f"글자 {len(areas['ocr'])}, 변화 {len(areas['pixel'])}, 물건 {'영역 안' if areas['object'] else '전체'}" if areas else "기본"))

    @contextmanager
    def watching(self, live_id, channel, one):
        """방송하는 동안 사이트를 살핀다.

        키를 새로 만들면 사이트에서는 바로 끝나지만 조각은 계속 올라온다. 두 번 이어서 목록에 없으면 그만둔다.
        스트리머가 탐지 영역을 바꾸면 해설을 끊지 않고 바꾼다. 받지 못하면 쓰던 것을 그대로 쓴다.
        """
        self.gone.clear()
        over = threading.Event()

        def look():
            missed = 0
            self.follow(live_id, channel, one)
            while not over.wait(CHECK) and missed < 2:
                try:
                    missed = 0 if live_id in (r[0] for r in self.find()) else missed + 1
                except MISSING:
                    pass  # 답을 못 받은 것은 끝난 것이 아니다
                self.follow(live_id, channel, one)
            if missed >= 2:
                self.gone.set()

        eye = threading.Thread(target=look, daemon=True)
        eye.start()
        try:
            yield
        finally:
            over.set()
            eye.join(6)


def clean(folder):
    """방송 화면이 PC에 쌓이지 않게 지운다. 걸린 시간 기록과 사람이 남긴 평가만 둔다."""
    for left in reversed(range(10)):
        rest = [x for x in folder.iterdir() if x.name not in ("onair.jsonl", "review.json")]
        for x in rest:
            try:
                shutil.rmtree(x) if x.is_dir() else x.unlink()
            except OSError:  # 방금 멈춘 프로그램이 아직 쥐고 있다
                if not left:
                    print(f"지우지 못함: {x}", flush=True)
        if not rest:
            return
        time.sleep(0.3)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--channel", type=int, action="append", default=[], help="맡을 채널 번호. 여러 번 적을 수 있다")
    ask.add_argument("--all", action="store_true", help="모든 채널의 방송을 맡는다")
    ask.add_argument("--hours", type=float, default=3.0, help="하루에 해설을 만드는 시간의 한도")
    ask.add_argument("--keep", action="store_true", help="방송이 끝난 뒤에도 영상과 묶음, 그림을 out/에 남긴다. review.py로 돌아볼 때 쓴다")
    settings(ask)
    ask = ask.parse_args()
    if bool(ask.channel) == ask.all:
        raise SystemExit("--channel로 맡을 채널을 적거나, 모두 맡으려면 --all을 쓰세요.")
    api = os.environ.get("API", "").rstrip("/")
    if not api.startswith(("https://", "http://")) or not os.environ.get("BUCKET"):
        raise SystemExit("환경변수 API(https://…/api/v1)와 BUCKET이 필요합니다.")
    script = read_script(ask.script)
    lock = socket.socket()
    try:
        lock.bind(("127.0.0.1", ALONE))
    except OSError:
        raise SystemExit("이 PC에서 워커가 이미 돌고 있습니다.") from None
    try:
        customs, speak = Customs(), voice.speaker(ask.voice, True)
        customs.find(ask.custom)
    except (Refused, voice.Failed) as why:
        raise SystemExit(str(why)) from None
    free = script and ask.voice == "windows"
    out = DATA / "out"
    out.mkdir(exist_ok=True)
    budget = Budget(ask.hours, out / ("worker-free.json" if free else "worker.json"))
    if not ask.keep:
        for folder in out.glob(f"{TITLE} 2*"):
            clean(folder)

    def own(channel):
        """이 PC에 저장한 탐지 범위. 채널과 같은 이름이 있으면 그것을 쓴다."""
        return next((x for x in customs.all() if x["name"] == channel), None) or customs.find(ask.custom)

    def areas(live_id, channel):
        return detection(api, live_id) or own(channel)

    def take(live_id, channel, ready):
        custom = own(channel)  # 스트리머가 정한 것은 watching이 곧 받아 바꾼다
        return Onair(Store(live_id), live_id, speak, ask.delay, ask.every, custom, script, ask.think, warm=ready, spend=one.spend, keep=ask.keep)

    warm = lambda: prepare(out, TITLE + " 보관" * ask.keep, ask.every, not script)  # noqa: E731
    one = Worker(lambda: lives(api), None if ask.all else set(ask.channel), take, warm, budget, ask.keep, areas)
    one.go()


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, signal.default_int_handler)  # docker stop으로 꺼도 쓴 시간을 적고 끝낸다
    try:
        main()
    except KeyboardInterrupt:
        pass
