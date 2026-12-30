"""올린 영상을 저장하고, prepare.py로 하나씩 처리하고, 지운다."""

import ctypes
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
from pathlib import Path
from typing import BinaryIO

MAX_SIZE = 2 << 30
SPARE = 1 << 30  # 영상을 저장한 뒤에도 디스크에 남겨 둘 크기
CHUNK = 1 << 20


class Refused(Exception):
    """올린 파일을 받지 않는 까닭. 화면에 그대로 보여 준다."""

    def __init__(self, status: int, text: str) -> None:
        super().__init__(text)
        self.status = status


class Body:
    """요청 본문. 얼마나 남았는지 알아야 이미 다 읽은 본문을 또 기다리지 않는다."""

    def __init__(self, stream: BinaryIO, size: int) -> None:
        self.stream, self.left = stream, size

    def read(self) -> bytes:
        part = self.stream.read(min(CHUNK, self.left))
        self.left -= len(part)
        return part


def clean_name(raw: str, allowed: dict) -> tuple[str, str]:
    """올린 파일 이름 → (Windows에서 안전한 이름, 확장자)"""
    name = unicodedata.normalize("NFC", raw).replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join("_" if c in '<>:"|?*' else c for c in name if not unicodedata.category(c).startswith("C"))
    stem, ext = os.path.splitext(name.strip())
    ext = ext.lower()
    if ext not in allowed:
        raise Refused(400, f"넣을 수 있는 파일은 {', '.join(e[1:] for e in allowed)}입니다.")
    stem = stem[:80].strip(" .") or "영상"
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", stem, re.I):
        stem = "_" + stem  # Windows가 장치 이름으로 쓰는 말
    return stem, ext


def free_stem(stem: str, used: set[str]) -> str:
    """결과가 확장자 없는 이름으로 저장되므로, 겹치면 번호를 붙인다."""
    used = {unicodedata.normalize("NFC", u).casefold() for u in used}
    name, n = stem, 2
    while name.casefold() in used:
        name, n = f"{stem} ({n})", n + 1
    return name


def check_video(path: Path) -> None:
    """깨진 파일은 처리하기 전에 알려 준다."""
    import av

    try:
        with av.open(str(path)) as box:
            if box.streams.video and next(box.decode(video=0), None):
                return
    except av.FFmpegError:
        pass
    raise Refused(400, "화면을 읽을 수 없는 파일입니다. 깨졌거나 영상이 아닙니다.")


class FileOperation(ctypes.Structure):
    """Windows의 SHFILEOPSTRUCTW"""

    _fields_ = [("hwnd", ctypes.c_void_p), ("func", ctypes.c_uint), ("source", ctypes.c_void_p),
                ("target", ctypes.c_void_p), ("flags", ctypes.c_ushort), ("aborted", ctypes.c_int),
                ("names", ctypes.c_void_p), ("title", ctypes.c_void_p)]


def recycle(paths: list[Path]) -> bool:
    """Windows 휴지통으로 보낸다. 다 보냈으면 True."""
    names = ctypes.create_unicode_buffer("\0".join(str(p) for p in paths) + "\0")  # 끝에 \0이 두 개 있어야 한다
    # 되돌릴 수 있게(0x40) 묻지 않고(0x10) 창 없이(0x4, 0x400). 휴지통에 못 넣어 완전히 지울 때만 묻는다(0x4000)
    job = FileOperation(func=3, source=ctypes.addressof(names), flags=0x40 | 0x10 | 0x4 | 0x400 | 0x4000)
    ctypes.windll.ole32.CoInitialize(None)
    try:
        code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(job))
    finally:
        ctypes.windll.ole32.CoUninitialize()
    return not code and not job.aborted and not any(p.exists() for p in paths)


class Jobs:
    """메모리가 적으므로 한 번에 하나만 처리한다. 서버를 끄면 기다리던 것은 사라진다."""

    def __init__(self, library, folder: Path, options: list[str]) -> None:
        self.library, self.folder, self.options = library, folder, options
        self.lock = threading.Lock()
        self.jobs: list[dict] = []
        self.queue: queue.Queue = queue.Queue()
        threading.Thread(target=self.work, daemon=True).start()

    def save(self, raw_name: str, body: Body, allowed: dict) -> str:
        """영상을 저장하고 처리 순서에 넣은 뒤, 저장한 이름을 준다."""
        stem, ext = clean_name(raw_name, allowed)
        if not body.left:
            raise Refused(400, "빈 파일입니다.")
        if body.left > MAX_SIZE:
            raise Refused(413, "2GB보다 큰 파일은 넣을 수 없습니다.")
        self.folder.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(self.folder).free < body.left + SPARE:
            raise Refused(507, "디스크에 남은 공간이 모자랍니다.")
        fd, temp = tempfile.mkstemp(prefix=".upload-", suffix=".part", dir=self.folder)
        try:
            with open(fd, "wb") as f:
                while body.left:
                    part = body.read()
                    if not part:
                        raise ConnectionError("올리다가 끊겼습니다.")
                    f.write(part)
            check_video(Path(temp))
            with self.lock:
                name = free_stem(stem, self.library.used_stems()) + ext
                os.rename(temp, self.folder / name)
        finally:
            Path(temp).unlink(missing_ok=True)
        self.add(self.folder / name)
        return name

    def add(self, video: Path) -> None:
        with self.lock:
            if any(j["name"] == video.name and j["state"] in ("wait", "run") for j in self.jobs):
                return
            self.jobs = [j for j in self.jobs if j["name"] != video.name]  # 전에 끝난 기록은 새것으로 바꾼다
            job = {"name": video.name, "video": video, "state": "wait", "step": "", "started": 0.0, "error": ""}
            self.jobs.append(job)
        self.queue.put(job)

    def remove(self, name: str) -> None:
        """영상과 거기서 나온 것을 모두 휴지통으로 보낸다."""
        with self.lock:
            if any(j["name"] == name and j["state"] == "run" for j in self.jobs):
                raise Refused(409, "처리하는 중이라 지울 수 없습니다. 끝난 뒤에 지워 주세요.")
            video = self.library.videos().get(name)
            if not video:
                raise Refused(404, "이미 지운 영상입니다.")
            if other := self.library.namesake(video):
                raise Refused(409, f"이름이 같은 다른 영상이 있어 결과를 구별할 수 없습니다. 한쪽 이름을 바꿔 주세요: {other}")
            for left in reversed(range(10)):
                try:
                    video.replace(video)  # 재생 중인 영상이면 여기서 막히고, 결과도 그대로 남는다
                    break
                except PermissionError:
                    if not left:
                        raise Refused(409, "다른 화면에서 재생 중이라 지우지 못했습니다. 그 화면을 닫고 다시 해 주세요.") from None
                    time.sleep(0.1)
            # 결과를 먼저 보낸다. 중간에 막히면 영상이 목록에 남아 다시 지울 수 있다
            paths = self.library.made_from(name)
            self.library.untrain({path.stem for path in paths if path.parent.name == "projects"})
            if not all(recycle([path]) for path in paths):
                raise Refused(500, "일부를 휴지통으로 보내지 못했습니다. 다른 화면에서 이 영상을 닫고 다시 지워 주세요.")
            if not recycle([video]):
                raise Refused(500, "영상을 휴지통으로 보내지 못했습니다. 다시 지워 주세요.")
            self.jobs = [j for j in self.jobs if j["name"] != name]

    def view(self) -> list[dict]:
        with self.lock:
            return [{"name": j["name"], "state": j["state"], "step": j["step"], "error": j["error"],
                     "seconds": int(time.monotonic() - j["started"]) if j["state"] == "run" else 0}
                    for j in self.jobs]

    def work(self) -> None:
        while True:
            job = self.queue.get()
            with self.lock:
                if not any(j is job for j in self.jobs):
                    continue  # 기다리는 동안 지웠다
                job.update(state="run", started=time.monotonic())
            try:
                error = self.process(job)
            except Exception as e:  # 하나가 잘못돼도 다음 영상은 처리한다
                error = f"처리하지 못했습니다: {e}"
            job.update(state="fail" if error else "done", error=error)

    def process(self, job: dict) -> str:
        """prepare.py가 적는 단계를 받아 적고, 실패하면 까닭을 준다."""
        command = [sys.executable, "-W", "ignore", str(Path(__file__).with_name("prepare.py")), str(job["video"]),
                   *self.options]
        with tempfile.TemporaryFile() as errors:
            run = subprocess.Popen(command, env={**os.environ, "PYTHONUTF8": "1"}, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=errors, encoding="utf-8", errors="replace")
            for line in run.stdout:
                if line.startswith(job["name"] + ": "):
                    job["step"] = line[len(job["name"]) + 2:].strip()
            if not run.wait():
                return ""
            errors.seek(0)
            text = errors.read().decode("utf-8", "replace")
        print(text, file=sys.stderr, flush=True)  # 자세한 까닭은 서버 창에 남긴다
        return next((x.strip() for x in reversed(text.splitlines()) if x.strip()), "까닭을 남기지 않고 멈췄습니다.")
