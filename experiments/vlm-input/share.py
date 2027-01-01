"""화면 공유 하나를 live.py에 이어 준다. 화면이 보낸 그림과 소리를 그대로 넘기고, live.py가 알리는 상태를 들고 있는다."""

import json
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import host
from api import usual
from common import DATA, kill, python
from jobs import Refused
from listen import HEAD

HERE = Path(__file__).resolve().parent
PYTHON = python("yolo-world")
SHOWN = 40  # 화면에 알려 주는 최근 해설 수. 0.25초마다 물어보므로 놓치지 않는다
BUSY = ("loading", "ready", "on", "ending")


class Share:
    """그래픽카드가 작아 한 번에 하나만 받는다. gpu는 영상 파일을 처리하는 Jobs와 함께 쓰는 자물쇠다."""

    def __init__(self, gpu, out=DATA / "out", command=None):
        self.gpu, self.out = gpu, out
        self.command = command or [str(PYTHON), "-W", "ignore", str(HERE / "live.py"), "--record"]
        self.shelf = None  # 목록. 시작과 끝을 알린다
        self.lock, self.pipe = threading.Lock(), threading.Lock()
        self.run, self.name, self.status, self.voices = None, "", {"state": "none"}, []

    def start(self, every=2.0, custom=None, api=None, delay=20.0):
        if not 2.0 <= every <= 3.0:  # NaN도 여기서 걸린다
            raise Refused(400, "프레임 간격은 2초에서 3초 사이로 골라 주세요.")
        if not 15 <= delay <= 60:
            raise Refused(400, "시청자 화면은 15초에서 60초 사이로 늦춰 주세요.")
        with self.lock:
            if self.status["state"] in BUSY:
                raise Refused(409, "이미 화면을 공유하고 있습니다. 먼저 멈춰 주세요.")
            if not self.gpu.acquire(blocking=False):
                raise Refused(409, "영상 파일을 처리하는 중입니다. 끝난 뒤에 공유해 주세요.")
            photo = None
            try:
                base = name = time.strftime("화면 공유 %Y-%m-%d %H.%M.%S")
                n = 2
                while (self.out / name).exists():
                    name, n = f"{base} ({n})", n + 1
                api = api or usual()
                if self.shelf:
                    self.shelf.begin(name, api)
                errors, photo = tempfile.TemporaryFile(), host.hand(api.host)
                self.run = subprocess.Popen([*self.command, f"--name={name}", "--every", str(every),
                                             *(["--voice", api.voice, "--delay", str(delay)] if api.on else [])], cwd=HERE,
                                            env=api.env() | ({host.ENV: str(photo)} if photo else {}), stdin=subprocess.PIPE,
                                            stdout=subprocess.PIPE, stderr=errors)
            except BaseException as why:
                self.gpu.release()
                host.drop(photo)
                if self.shelf:
                    self.shelf.ended(name, f"분석 프로그램을 켜지 못했습니다: {type(why).__name__}")
                raise
            self.name, self.status, self.voices = name, {"state": "loading"}, []
            if custom:
                self.change(name, custom)
            threading.Thread(target=self.follow, args=(self.run, errors, name, api, photo), daemon=True).start()
            return name

    def follow(self, run, errors, name, api, photo=None):
        end = {}
        try:
            for line in run.stdout:
                try:
                    said = json.loads(line)
                except ValueError:
                    continue  # 모델이 찍은 안내 글
                if isinstance(said, dict) and "state" in said:
                    self.status = {**self.status, **said} if said["state"] != "done" else {**self.status, "state": "ending"}
                elif isinstance(said, dict) and "voice" in said:
                    self.voices = [*self.voices, said["voice"]][-SHOWN:]
            run.stdout.close()
            failed = run.wait()
            errors.seek(0)
            text = api.hide(errors.read().decode("utf-8", "replace"))
            if failed:
                print(text, file=sys.stderr, flush=True)
                why = next((x.strip() for x in reversed(text.splitlines()) if x.strip()), "까닭을 남기지 않고 멈췄습니다.")
                end = {"state": "fail", "error": why}
            else:
                end = {"state": "done"}
        finally:
            errors.close()
            host.drop(photo)  # 분석 프로그램이 읽기 전에 죽었으면 남아 있다
            with self.lock:  # 끝났다고 알린 것을 보고 바로 다시 시작해도 거절되지 않게 함께 바꾼다
                self.status = {**self.status, **end}
                self.gpu.release()
            if self.shelf:
                self.shelf.ended(name, end.get("error", ""))

    def mine(self, name):
        if name != self.name or self.status["state"] not in BUSY:
            raise Refused(410, "이 화면 공유는 이미 끝났습니다.")

    def give(self, name, kind, body):
        self.mine(name)
        try:
            with self.pipe:
                self.run.stdin.write(HEAD.pack(kind, 0.0, len(body)) + body)
                self.run.stdin.flush()
        except (OSError, ValueError):  # 이미 멈추는 중이다
            raise Refused(410, "이 화면 공유는 이미 끝났습니다.") from None

    def change(self, name, custom):
        """탐지 범위를 바꾼다. None이면 기본 방식으로 돌아간다. live.py가 모델을 켜는 동안에는 읽지 않으므로 파이프(4KB)에 들어갈 만큼 짧게 적는다."""
        self.give(name, b"C", json.dumps(custom, ensure_ascii=False, separators=(",", ":")).encode())

    def stop(self, name):
        """입력을 끊는다. live.py는 남은 것을 묶고 스스로 끝난다."""
        self.mine(name)
        with self.pipe:
            try:
                self.run.stdin.close()
            except OSError:
                pass

    def view(self):
        return {"name": self.name, **self.status, "voices": self.voices}

    def kill(self):
        if self.run:
            kill(self.run)
