"""올린 영상을 저장하고 prepare.py로 하나씩 처리한다. (input-timeline의 jobs.py를 줄인 것)"""

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
from contextlib import suppress
from pathlib import Path

from common import DATA, python

HERE = Path(__file__).resolve().parent
PYTHON = python("live-narration", "small", "claude")
TYPES = {".mp4": "video/mp4", ".mkv": "video/x-matroska", ".mov": "video/quicktime", ".webm": "video/webm"}
BIGGEST = 2 << 30
SPARE = 1 << 30  # 영상을 저장한 뒤에도 디스크에 남겨 둘 크기


class Refused(Exception):
    """올린 파일을 받지 않는 까닭. 화면에 그대로 보여 준다."""

    def __init__(self, status, text):
        super().__init__(text)
        self.status = status


def clean_name(raw):
    """올린 파일 이름 → (Windows에서 안전한 이름, 확장자)"""
    name = unicodedata.normalize("NFC", raw).replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join("_" if c in '<>:"|?*' else c for c in name if not unicodedata.category(c).startswith("C"))
    stem, ext = os.path.splitext(name.strip())
    if ext.lower() not in TYPES:
        raise Refused(400, f"넣을 수 있는 파일은 {', '.join(e[1:] for e in TYPES)}입니다.")
    stem = stem[:80].strip(" .") or "영상"
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", stem, re.I):
        stem = "_" + stem  # Windows가 장치 이름으로 쓰는 말
    return stem, ext.lower()


class Jobs:
    """램과 그래픽카드가 작아 한 번에 하나만 처리한다. 서버를 끄면 기다리던 것은 사라진다."""

    def __init__(self, videos=DATA / "videos", out=DATA / "out", command=None):
        self.videos, self.out = videos, out
        self.command = command or [str(PYTHON), "-W", "ignore", str(HERE / "prepare.py")]
        self.lock, self.jobs, self.queue, self.now = threading.Lock(), [], queue.Queue(), None
        self.parts = videos.parent / "parts"  # prepare.py가 뽑아 둔 글자와 말
        self.shelf = None  # 목록. 시작과 끝을 알린다
        self.stopping = False  # 서버를 끄는 중이면 새로 시작하지 않는다
        for left in videos.glob(".upload-*.part"):  # 올리는 중에 서버가 꺼져 남은 조각
            with suppress(OSError):
                left.unlink()
        self.gpu = threading.Lock()  # 화면 공유(share.py)와 동시에 돌지 않게 한다
        threading.Thread(target=self.work, daemon=True).start()

    def save(self, raw_name, stream, size, every=2.0, custom=None, api=None):
        """영상을 저장하고 처리 순서에 넣은 뒤, 결과 이름을 준다."""
        stem, ext = clean_name(raw_name)
        if not 2.0 <= every <= 3.0:  # NaN도 여기서 걸린다
            raise Refused(400, "프레임 간격은 2초에서 3초 사이로 골라 주세요.")
        if size <= 0:
            raise Refused(400, "빈 파일입니다.")
        if size > BIGGEST:
            raise Refused(413, "2GB보다 큰 파일은 넣을 수 없습니다.")
        self.videos.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(self.videos).free < size + SPARE:
            raise Refused(507, "디스크에 남은 공간이 모자랍니다.")
        fd, temp = tempfile.mkstemp(prefix=".upload-", suffix=".part", dir=self.videos)
        try:
            with open(fd, "wb") as file:
                while size:
                    part = stream.read(min(1 << 20, size))
                    if not part:
                        raise ConnectionError("올리다가 끊겼습니다.")
                    file.write(part)
                    size -= len(part)
            os.chmod(temp, 0o644)  # 임시 파일은 만든 사람만 읽을 수 있다
            with self.lock:
                used = {p.stem.casefold() for p in self.videos.iterdir()}
                # 같은 이름의 옛 글자와 말이 남아 있으면 다른 영상에 그대로 쓰이므로 parts도 본다
                used |= {p.name.casefold() for folder in (self.out, self.parts) if folder.exists() for p in folder.iterdir()}
                name, n = stem, 2
                while name.casefold() in used:
                    name, n = f"{stem} ({n})", n + 1
                video = self.videos / (name + ext)
                os.rename(temp, video)
                job = {"name": name, "video": video, "every": every, "custom": custom, "state": "wait", "step": "", "started": 0.0,
                       "took": 0, "error": ""}
                if api is None:
                    from api import usual  # api.py가 이 파일의 Refused를 쓴다

                    api = usual()
                job["api"] = api
                if self.shelf:
                    self.shelf.begin(name, api, waiting=True)
                self.jobs.append(job)
        finally:
            Path(temp).unlink(missing_ok=True)
        self.queue.put(job)
        return name

    def view(self):
        with self.lock:
            return [{k: j[k] for k in ("name", "state", "step", "error")}
                    | {"seconds": int(time.monotonic() - j["started"]) if j["state"] == "run" else j["took"]}
                    for j in self.jobs]

    def forget(self, name):
        """지운 테스트를 목록에서 뺀다. 도는 것은 빼지 않는다."""
        with self.lock:
            self.jobs = [j for j in self.jobs if j["name"] != name or j["state"] in ("wait", "run")]

    def work(self):
        while True:
            job = self.queue.get()
            with self.gpu:
                if self.stopping:
                    return
                job.update(started=time.monotonic(), state="run")
                if self.shelf:
                    self.shelf.running(job["name"])
                try:
                    error = self.process(job)
                except Exception as e:  # 하나가 잘못돼도 다음 영상은 처리한다
                    error = f"처리하지 못했습니다: {e}"
            if self.shelf and not self.stopping:  # 끄는 중이면 다음에 켤 때 shelf가 정리한다
                self.shelf.ended(job["name"], error)
            job.update(took=int(time.monotonic() - job["started"]), state="fail" if error else "done", error=error)
            job["api"] = None  # 다 쓴 키를 들고 있지 않는다

    def process(self, job):
        command = [*self.command, str(job["video"]), f"--name={job['name']}", "--every", str(job["every"])]
        if job["custom"]:
            command += ["--custom", json.dumps(job["custom"])]
        import host  # host.py가 이 파일의 Refused를 쓴다

        photo = host.hand(job["api"].host)
        try:
            return self.watch(job, command, job["api"].env() | ({host.ENV: str(photo)} if photo else {}))
        finally:
            host.drop(photo)  # 분석 프로그램이 읽기 전에 죽었으면 남아 있다

    def watch(self, job, command, env):
        with tempfile.TemporaryFile() as errors:
            self.now = run = subprocess.Popen(
                command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=errors, encoding="utf-8", errors="replace",
                # 서버 창의 Ctrl+C가 여기까지 오면 일부만 죽는다. 끄는 일은 server.py의 stop에 맡긴다
                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
            for line in run.stdout:
                if line.startswith("단계: "):
                    job["step"] = line[4:].strip()
            run.stdout.close()
            failed, self.now = run.wait(), None
            if not failed:
                return ""
            errors.seek(0)
            text = job["api"].hide(errors.read().decode("utf-8", "replace"))
        print(text, file=sys.stderr, flush=True)  # 자세한 까닭은 서버 창에 남긴다
        return next((x.strip() for x in reversed(text.splitlines()) if x.strip()), "까닭을 남기지 않고 멈췄습니다.")
