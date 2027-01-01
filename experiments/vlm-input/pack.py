"""테스트 하나를 파일(zip) 하나로 내보내고, 다른 컴퓨터에서 받은 파일을 목록에 넣는다. 모델도 API 키도 쓰지 않는다.

zip 안: test.json(이름과 상태), out/이름/에 있던 것 가운데 화면이 쓰는 파일(FILES), 올린 영상이면 source.확장자.
남이 준 파일이므로 정한 이름만 꺼내고, 결과 화면이 읽을 수 있는지 본 뒤에야 목록에 넣는다.
"""

import json
import os
import re
import shutil
import time
import uuid
import zipfile
import zlib
from contextlib import suppress
from pathlib import Path

import view
from common import DATA, save
from custom import check, number
from jobs import BIGGEST, SPARE, TYPES, Refused, clean_name

KIND, VERSION = "narration-test", 1
FILES = re.compile(r"(index|asked|narration|ocr)\.json|video\.mp4|voice/\d{3,6}(-\d)?\.wav|\d{3,6}/((bundle|answer)\.json|send\.txt|\d{1,9}(\.\d{1,6})?\.jpg)", re.ASCII)
SOURCE = re.compile(r"source(" + "|".join(map(re.escape, TYPES)) + ")", re.ASCII)
MOST = 200_000  # 파일 수. 2시간을 5초마다 넘겨도 5만 개쯤이다
TEXT = 64 << 20  # json과 글 파일 하나의 가장 큰 크기
STRANGE = "이 화면에서 내보낸 파일이 아니거나 깨졌습니다."


def bare(text):
    """오류 글에 섞인 이 컴퓨터의 폴더 이름을 지운다. 사용자 이름이 들어 있을 수 있다."""
    for home in (str(DATA), str(Path.home())):
        text = text.replace(home, "…")
    return text


def room(folder, size):
    folder.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(folder).free < size + SPARE:
        raise Refused(507, "디스크에 남은 공간이 모자랍니다.")


# ---- 내보내기 ----

def export(shelf, name):
    """zip으로 묶어 임시 파일의 경로를 준다. 다 보낸 뒤에 부른 쪽이 지운다."""
    folder, index = shelf.folder(name), shelf.index(name)
    if not folder or not index or not index["buffers"]:
        raise Refused(404, "내보낼 결과가 없습니다. 지워졌거나 아직 만들어지지 않았습니다.")
    state = shelf.state(name)
    if state["state"] not in ("done", "fail"):
        raise Refused(409, "아직 처리하는 중입니다. 끝난 뒤에 내보내 주세요.")
    files = {rest: f for f in sorted(folder.rglob("*")) if f.is_file() and not f.is_symlink() and FILES.fullmatch(rest := f.relative_to(folder).as_posix())}
    source = None if "video.mp4" in files else shelf.video(name)
    if source:
        files[f"source{source.suffix.lower()}"] = source
    size = sum(f.stat().st_size for f in files.values())
    if size > BIGGEST - (1 << 20):
        raise Refused(413, "2GB보다 큰 테스트는 내보낼 수 없습니다.")
    room(shelf.bin, size)
    told = {"index.json": index | {"video": None},
            # 올린 영상의 글자는 out/ 밖(parts/)에 있을 수 있어, 화면에 보이는 그대로 넣는다
            "ocr.json": view.ocr(folder, index, shelf.parts / name),
            "test.json": {"kind": KIND, "version": VERSION, "name": name, "state": state["state"], "error": bare(state["error"]),
                          "trouble": bare(str(state.get("trouble") or "")), "made": state["made"], "api": state.get("api") or {}}}
    temp = shelf.bin / f"{uuid.uuid4().hex}.zip"
    try:
        with zipfile.ZipFile(temp, "w") as box:
            for rest, file in files.items():
                if rest not in told:  # 그림과 영상은 이미 압축돼 있다
                    box.write(file, rest, zipfile.ZIP_DEFLATED if rest.endswith((".json", ".txt", ".wav")) else zipfile.ZIP_STORED)
            for rest, what in told.items():
                box.writestr(rest, json.dumps(what, ensure_ascii=False), zipfile.ZIP_DEFLATED)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return temp


# ---- 가져오기 ----

def receive(shelf, stream, size):
    """올라온 파일을 임시로 저장한다."""
    if size <= 0:
        raise Refused(400, "빈 파일입니다.")
    if size > BIGGEST:
        raise Refused(413, "2GB보다 큰 파일은 넣을 수 없습니다.")
    room(shelf.bin, size)
    temp = shelf.bin / f"{uuid.uuid4().hex}.zip"
    try:
        with temp.open("wb") as file:
            while size:
                part = stream.read(min(1 << 20, size))
                if not part:
                    raise ConnectionError("올리다가 끊겼습니다.")
                file.write(part)
                size -= len(part)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return temp


def load(shelf, file):
    """받은 zip을 확인해 목록에 넣고 이름을 준다. 잘못됐으면 아무것도 남기지 않는다."""
    away = shelf.bin / uuid.uuid4().hex
    try:
        away.mkdir(parents=True)
        try:
            with zipfile.ZipFile(file) as box:
                told, source = unpack(shelf, box, away)
            index = look(away)
        except (zipfile.BadZipFile, zipfile.LargeZipFile, zlib.error, ArithmeticError, NotImplementedError, RuntimeError, EOFError, KeyError, TypeError, ValueError, AttributeError, IndexError) as why:
            raise Refused(400, STRANGE) from why
        return place(shelf, away, told, index, source)
    finally:
        shutil.rmtree(away, ignore_errors=True)


def unpack(shelf, box, away):
    """정한 이름의 파일만 꺼낸다. (test.json의 내용, 올린 영상)"""
    items = box.infolist()
    names = [x.filename for x in items]
    if len(items) > MOST or len(set(names)) != len(names) or not {"test.json", "index.json"} <= set(names):
        raise Refused(400, STRANGE)
    if any(not (n == "test.json" or FILES.fullmatch(n) or SOURCE.fullmatch(n)) for n in names) or sum(bool(SOURCE.fullmatch(n)) for n in names) > 1:
        raise Refused(400, STRANGE)
    if any(x.file_size > TEXT for x in items if x.filename.endswith((".json", ".txt"))):
        raise Refused(400, STRANGE)
    if (size := sum(x.file_size for x in items)) > BIGGEST:  # 푼 크기. zipfile은 적힌 크기보다 더 풀지 않는다
        raise Refused(413, "풀면 2GB가 넘는 파일은 넣을 수 없습니다.")
    room(shelf.bin, size)
    told = json.loads(box.read("test.json"))
    if told["kind"] != KIND or type(told["version"]) is not int:
        raise Refused(400, STRANGE)
    if told["version"] > VERSION:
        raise Refused(400, "더 새로운 버전에서 내보낸 파일입니다. 이 프로그램을 새로 받은 뒤 다시 넣어 주세요.")
    source = None
    for x in items:
        if x.filename == "test.json":
            continue
        to = away / x.filename
        to.parent.mkdir(exist_ok=True)
        with box.open(x) as come, to.open("xb") as go:
            shutil.copyfileobj(come, go, 1 << 20)
        if SOURCE.fullmatch(x.filename):
            source = to
    return told, source


def look(folder):
    """결과 화면이 읽는 대로 한 번 읽어 본다. 모양이 다르면 여기서 오류가 난다."""
    index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    buffers = index["buffers"]
    if not isinstance(buffers, list) or not buffers or not all(type(b["n"]) is int and b["n"] > 0 and number(b["start"]) and number(b["end"]) for b in buffers):
        raise ValueError("buffers")
    if index.get("duration") is not None and not number(index["duration"]):
        raise ValueError("duration")
    index["custom"] = check(index["custom"]) if index.get("custom") is not None else None
    for tab in view.TABS.values():
        json.dumps(tab(folder, index), allow_nan=False)  # 브라우저는 NaN을 읽지 못한다
    view.meta("", folder, index, {"state": "done", "error": ""}, None)
    return index


def place(shelf, away, told, index, source):
    """이름을 정해 제자리로 옮긴다. 같은 이름이 있으면 (2)를 붙인다."""
    used = told.get("api") if isinstance(told.get("api"), dict) else {}
    state = {"state": "fail" if told.get("state") == "fail" else "done", "error": str(told.get("error") or "")[:500], "trouble": str(told.get("trouble") or "")[:500],
             "made": told["made"] if number(told.get("made")) and 0 <= told["made"] < 1e11 else 0, "got": time.time(),
             "api": {"on": used.get("on") is True} | {k: str(used.get(k) or "")[:100] for k in ("model", "voice", "tts")}}
    stem = clean_name(str(told["name"]) + ".mp4")[0]
    with shelf.jobs.lock if shelf.jobs else shelf.lock:  # 올리는 영상과 같은 이름을 고르지 않게 한다
        taken = {p.stem.casefold() if folder == shelf.videos else p.name.casefold()
                 for folder in (shelf.out, shelf.videos, shelf.parts) if folder.is_dir() for p in folder.iterdir()}
        name, n = stem, 2
        while name.casefold() in taken:
            name, n = f"{stem} ({n})", n + 1
        video = shelf.videos / (name + source.suffix) if source else None
        save(away / "index.json", index | {"video": video.name if video else None})
        save(away / "state.json", state)
        shelf.out.mkdir(parents=True, exist_ok=True)
        if video:
            shelf.videos.mkdir(parents=True, exist_ok=True)
            shelf.move(source, video)
        try:
            shelf.move(away, shelf.out / name)
        except OSError:
            if video:
                with suppress(OSError):
                    os.remove(video)
            raise
    return name
