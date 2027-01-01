"""지금까지 한 테스트들. 목록과 진행 상태, 분석 뒤의 마무리(finish.py), 지우기를 맡는다.

상태는 out/이름/state.json에 있어 서버를 껐다 켜도 남는다. API 키는 마무리가 끝날 때까지 메모리에만 있다.
"""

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
import uuid
from pathlib import Path, PureWindowsPath

import api
from common import DATA, HERE, kill, python, save
from finish import read
from jobs import Refused

ACTIVE = ("wait", "run", "finish")
LIVE = {"loading": "모델 켜는 중", "ready": "화면을 기다리는 중", "on": "화면 분석 중", "ending": "남은 것을 묶는 중"}
CUT = "서버가 꺼져 분석이 중간에 끊겼습니다."


class Shelf:
    def __init__(self, out=DATA / "out", videos=DATA / "videos", parts=DATA / "parts", jobs=None, share=None, command=None):
        self.out, self.videos, self.parts, self.jobs, self.share = out, videos, parts, jobs, share
        self.command = command or [str(python("yolo-world")), "-W", "ignore", str(HERE / "finish.py")]
        self.lock, self.queue, self.now, self.stopping = threading.RLock(), queue.Queue(), None, False
        self.keys, self.steps, self.seen = {}, {}, {}  # 이름 → API 설정, 마무리 진행, 읽어 둔 index.json
        self.held = {}  # 디스크가 가득 차 적지 못한 상태
        self.bin = out.parent / ".deleting"
        shutil.rmtree(self.bin, ignore_errors=True)  # 지우다가 꺼져 남은 것
        for one in (jobs, share):
            if one is not None:
                one.shelf = self
        self.recover()
        threading.Thread(target=self.work, daemon=True).start()

    # ---- 상태 ----

    def folder(self, name):
        """out/ 바로 아래에 진짜로 있는 폴더만. 바로가기(링크)는 밖을 가리킬 수 있어 뺀다."""
        if not isinstance(name, str) or name in ("", ".", "..") or Path(name).name != name:
            return None
        one = self.out / name
        return one if one.is_dir() and one.resolve() == self.out.resolve() / name and any(
            (one / f).is_file() for f in ("state.json", "index.json")) else None

    def names(self):
        return [f.name for f in self.out.iterdir() if self.folder(f.name)] if self.out.is_dir() else []

    def index(self, name):
        """index.json. 목록을 1초마다 물어보므로 바뀌었을 때만 다시 읽는다."""
        file = self.out / name / "index.json"
        try:
            stamp = file.stat().st_mtime_ns
        except OSError:
            return None
        old = self.seen.get(name)
        if not old or old[0] != stamp:
            got = read(file)
            if not isinstance(got, dict) or not isinstance(got.get("buffers"), list):
                return old[1] if old else None  # 마침 쓰는 중이다
            old = self.seen[name] = stamp, got
        return old[1]

    def state(self, name):
        got = self.held.get(name) or read(self.out / name / "state.json")
        if isinstance(got, dict) and got.get("state") in (*ACTIVE, "done", "fail"):
            return got | {"made": got["made"] if isinstance(got.get("made"), (int, float)) else 0, "error": str(got.get("error") or "")}
        file = self.out / name / "index.json"  # 이 화면이 생기기 전의 결과
        return {"state": "done", "error": "", "made": file.stat().st_mtime if file.is_file() else 0, "api": {}}

    def write(self, name, **change):
        with self.lock:
            if (self.out / name).is_dir():
                self.keep(name, self.state(name) | change)

    def keep(self, name, state):
        """적지 못해도 여기서 멈추면 뒤의 테스트까지 모두 선다. 메모리에 들고 계속한다."""
        try:
            save(self.out / name / "state.json", state)
            self.held.pop(name, None)
        except OSError as why:
            self.held[name] = state
            print(f"상태를 적지 못함: {why.strerror}", file=sys.stderr, flush=True)

    def begin(self, name, which, waiting=False):
        """분석을 시작했다. 결과가 나오기 전에도 목록에 보이게 바로 적는다."""
        (self.out / name).mkdir(parents=True, exist_ok=True)
        with self.lock:
            self.keys[name] = which
            self.keep(name, {"state": "wait" if waiting else "run", "error": "", "made": time.time(), "api": which.note()})

    def running(self, name):
        self.write(name, state="run")

    def ended(self, name, error=""):
        """분석 프로그램이 끝났다. 묶음이 하나라도 있으면 실패했어도 거기까지는 볼 수 있게 마무리한다."""
        if self.stopping:  # 끄느라 멈춘 것이다. 다음에 켤 때 recover가 정리한다
            return
        which = self.keys.get(name) or api.Api()
        error = which.hide(error)
        if self.index(name) and self.index(name)["buffers"]:
            self.write(name, state="finish", error=error)
            self.queue.put(name)
        else:
            self.keys.pop(name, None)
            self.write(name, state="fail", error=error or "묶음이 만들어지기 전에 끝났습니다.")

    def recover(self):
        """서버가 꺼질 때 하던 것. 묶음이 남아 있으면 마무리만 다시 한다."""
        for name in self.names():
            state = self.state(name)
            if state["state"] not in ACTIVE:
                continue
            if state["state"] != "finish":
                state["error"] = CUT
            if self.index(name) and self.index(name)["buffers"]:
                self.write(name, state="finish", error=state["error"])
                self.queue.put(name)
            else:
                self.write(name, state="fail", error=state["error"] or CUT)

    # ---- 목록 ----

    def list(self):
        live = self.share.view() if self.share else {}
        jobs = {j["name"]: j for j in self.jobs.view()} if self.jobs else {}
        rows = [self.row(name, live if live.get("name") == name else {}, jobs.get(name, {})) for name in self.names()]
        return sorted((r for r in rows if r), key=lambda r: -(r["got"] or r["made"]))  # 가져온 것은 가져온 때로 세워 위에 보이게 한다

    def row(self, name, live, job):
        try:
            return self.told(name, live, job)
        except OSError:  # 마침 지워졌다
            return None
        except (KeyError, TypeError, ValueError, AttributeError, IndexError):  # 깨진 결과 하나 때문에 목록이 안 열리면 안 된다
            return {"name": name, "made": 0, "got": 0, "state": "fail", "error": "저장된 결과가 깨져 읽지 못합니다.", "duration": None, "step": "", "part": None,
                    "left": None, "seconds": None, "open": False, "thumb": False}

    def told(self, name, live, job):
        state, index = self.state(name), self.index(name)
        now, step = state["state"], {"step": "", "part": None, "left": None}
        duration = index.get("duration") if index else None
        if now == "wait":
            step["step"] = "앞의 분석이 끝나기를 기다리는 중"
        elif now == "run" and live:
            step["step"] = LIVE.get(live["state"], "")
            duration = live.get("t", duration)
            if live["state"] == "on":
                step["step"] += f" · 묶음 {live.get('bundles', 0)}개"
        elif now == "run":
            step["step"] = job.get("step") or "시작하는 중"
            if found := re.search(r" (\d+)%$", step["step"]):
                step |= {"step": step["step"][:found.start()], "part": int(found[1]) / 100}
        elif now == "finish":
            step |= self.steps.get(name) or {"step": "앞의 마무리를 기다리는 중"}
        return {"name": name, "made": state.get("made", 0), "got": state["got"] if isinstance(state.get("got"), (int, float)) else 0, "state": now, "error": state.get("error", ""), "duration": duration, **step,
                "seconds": job.get("seconds") if now == "run" and not live else None,
                "open": now in ("done", "fail") and bool(index and index["buffers"]), "thumb": self.thumb(name) is not None}

    def thumb(self, name):
        """대표 그림. 앞에서 셋째 안의 묶음에 든 마지막 그림이다. 첫 그림은 화면을 고르는 창일 때가 많다."""
        index = self.index(name)
        for b in reversed((index or {"buffers": []})["buffers"][:3]):
            if found := sorted((self.out / name / f"{b['n']:03d}").glob("*.jpg")):
                return found[-1]
        return None

    def video(self, name):
        """원본 영상. 화면 공유는 녹화한 것, 파일은 올린 것."""
        if not self.folder(name):
            return None
        made = self.out / name / "video.mp4"
        if made.is_file():
            return made
        file = self.origin(name)
        return file if file and file.suffix.lower() in (".mp4", ".mov", ".mkv", ".webm") and file.is_file() else None

    def origin(self, name):
        """index.json에 적힌 영상. 다른 컴퓨터나 도커에서 옮겨 왔으면 주소가 다르므로 videos/에서 같은 이름을 찾는다."""
        wrote = (self.index(name) or {}).get("video")
        if not isinstance(wrote, str) or not wrote:
            return None
        here = self.videos / PureWindowsPath(wrote).name  # 윈도우 주소와 리눅스 주소를 모두 나눈다
        return here if not Path(wrote).is_file() and here.is_file() else Path(wrote)

    # ---- 마무리 ----

    def work(self):
        while (name := self.queue.get()) is not None:
            if self.stopping:
                return
            try:
                error, trouble = self.finish(name)
            except Exception as why:  # 하나가 잘못돼도 다음 것은 마무리한다
                error, trouble = f"마무리하지 못했습니다: {type(why).__name__}", ""
            if self.stopping:  # 상태를 finish로 두면 다음에 켤 때 이어서 한다
                return
            self.steps.pop(name, None)
            self.keys.pop(name, None)
            error = self.state(name).get("error") or error
            self.write(name, state="fail" if error else "done", error=error, trouble=trouble)

    def finish(self, name):
        state = self.state(name)
        which = self.keys.get(name) or api.Api(**state["api"] if state.get("api") else {})
        self.steps[name] = {"step": "마무리 시작"}
        trouble, begun, step = "", time.monotonic(), None
        with tempfile.TemporaryFile() as errors:
            self.now = run = subprocess.Popen(
                [*self.command, f"--name={name}", "--voice", which.voice if which.on else "none", "--out", str(self.out)], cwd=HERE,
                env=which.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=errors, encoding="utf-8", errors="replace",
                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
            for line in run.stdout:
                try:
                    said = json.loads(line)
                except ValueError:
                    continue
                trouble = said.get("trouble", trouble)
                if said["step"] != step:
                    step, begun = said["step"], time.monotonic()
                done, total = said.get("done"), said.get("total")
                # 남은 시간은 이번에 실제로 걸린 시간으로만 센다
                self.steps[name] = {"step": step + (f" {done}/{total}" if total else ""), "part": done / total if total else None,
                                    "left": round((time.monotonic() - begun) / done * (total - done)) if total and done else None}
            run.stdout.close()
            failed, self.now = run.wait(), None
            errors.seek(0)
            text = which.hide(errors.read().decode("utf-8", "replace"))
        if text.strip():
            print(text, file=sys.stderr, flush=True)
        if not failed:
            return "", trouble
        return next((x.strip() for x in reversed(text.splitlines()) if x.strip()), "까닭을 남기지 않고 멈췄습니다."), trouble

    def stop(self):
        self.stopping = True
        self.queue.put(None)
        if run := self.now:
            kill(run)

    # ---- 지우기 ----

    def delete(self, name):
        """이 테스트의 결과, 올린 영상, 미리 뽑은 글자와 말을 모두 지운다. 다른 테스트가 함께 쓰는 영상은 남긴다."""
        with self.lock:
            folder = self.folder(name)
            if not folder:
                raise Refused(404, "없는 테스트입니다. 이미 지워졌을 수 있습니다.")
            if self.state(name)["state"] in ACTIVE:
                raise Refused(409, "아직 처리하는 중입니다. 끝난 뒤에 지워 주세요.")
            shared = {v.resolve() for other in self.names() if other != name if (v := self.origin(other))}
            mine = self.origin(name)  # 이름이 다른 테스트가 올린 영상을 마지막까지 쓴 것일 수 있다
            mine = mine and mine.resolve()
            own = [v for v in self.videos.iterdir() if v.is_file() and (v.stem == name or v.resolve() == mine) and v.resolve() not in shared] \
                if self.videos.is_dir() else []
            part = self.parts / name
            targets = [*own, *([part] if part.is_dir() and part.resolve() == self.parts.resolve() / name else []), folder]
            away = self.bin / uuid.uuid4().hex
            away.mkdir(parents=True)
            moved = []
            try:
                for i, one in enumerate(targets):  # 한 번에 사라지게 먼저 옮긴다. 하나라도 못 옮기면 되돌린다
                    to = away / f"{i}{one.suffix if one.is_file() else ''}"
                    self.move(one, to)
                    moved.append((to, one))
            except OSError as why:
                for to, one in reversed(moved):
                    os.rename(to, one)
                away.rmdir()
                raise Refused(409, "다른 곳에서 파일을 쓰고 있어 지우지 못했습니다. 이 영상을 보는 창을 닫고 다시 해 주세요.") from why
            self.seen.pop(name, None)
            self.held.pop(name, None)
        if self.jobs:  # 자물쇠를 쥔 채 부르면 올리기를 끝내는 쪽과 서로 기다린다
            self.jobs.forget(name)
        shutil.rmtree(away, ignore_errors=True)
        if away.exists():
            raise Refused(500, f"목록에서는 뺐지만 파일 일부가 남았습니다. 서버를 다시 켜면 지웁니다: {away}")

    @staticmethod
    def move(one, to):
        for left in reversed(range(15)):
            try:
                return os.rename(one, to)
            except PermissionError:  # 방금 보낸 파일이 아직 열려 있을 수 있다
                if not left:
                    raise
                time.sleep(0.2)
