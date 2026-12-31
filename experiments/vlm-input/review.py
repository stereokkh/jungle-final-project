"""끝난 방송의 해설이 무엇을 보고 만들어졌고 어디에 들어갔는지 돌아보는 화면. 이 PC에서만 열린다.

worker.py나 onair.py를 --keep으로 켜 두어야 방송 영상까지 남는다. 영상이 없는 기록은 그림으로 본다.
사용법: ..\\yolo-world\\.venv\\Scripts\\python review.py [--vlm]   →  http://localhost:8850
"""

import argparse
import io
import json
import os
import re
import threading
import time
from http.server import ThreadingHTTPServer
from urllib.parse import parse_qs, unquote

import av

import server
import vlm
from api import MODELS
from server import HERE, KINDS, Page, find, results

VERDICTS = ("", "good", "bad")
LONG = 20_000  # 지시문과 고친 글의 가장 긴 길이


def read(file, otherwise=None):
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return otherwise


def rows(folder):
    """onair.jsonl. 도중에 꺼져 반만 적힌 줄은 뺀다."""
    out = []
    try:
        for line in (folder / "onair.jsonl").read_text(encoding="utf-8", errors="replace").split("\n"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def segments(folder, mixed):
    """차례대로 이은 조각. mixed면 해설을 섞어 올린 것이 있는 자리에 그것을 넣는다."""
    video = folder / "video"
    plain = sorted(x for x in video.glob("*.ts") if x.stem.isdecimal())
    return [ad if mixed and (ad := x.with_name(f"{x.stem}-ad.ts")).is_file() else x for x in plain]


class Chain(io.RawIOBase):
    """조각을 파일 하나처럼 읽는다. 조각의 시각은 이미 이어져 있다."""

    def __init__(self, files):
        self.files, self.now = iter(files), None

    def readable(self):
        return True

    def read(self, size=-1):
        while True:
            if self.now is None:
                file = next(self.files, None)
                if file is None:
                    return b""
                self.now = file.open("rb")
            if got := self.now.read(size):
                return got
            self.now.close()
            self.now = None


def join(files, out):
    """브라우저가 틀 수 있는 mp4로 옮긴다. 다시 압축하지 않는다. 첫 화면이 0초라 onair.jsonl의 시각과 맞는다."""
    chain = Chain(files)
    try:
        with av.open(chain, format="mpegts") as box, av.open(str(out), "w", format="mp4") as new:
            ways = {s.index: new.add_stream_from_template(s) for s in (*box.streams.video[:1], *box.streams.audio[:1])}
            zero, early, last = None, [], {}
            for p in box.demux(*(box.streams[i] for i in ways)):
                if p.dts is None:
                    continue
                if zero is None and p.stream.type == "video":
                    zero = p.pts * p.time_base
                early.append(p)
                if zero is None:
                    continue
                for one in early:
                    shift = round(zero / one.time_base)
                    one.pts, one.dts = one.pts - shift, one.dts - shift
                    if one.stream.type == "audio" and one.pts < 0:
                        continue
                    if one.dts <= last.get(one.stream.index, -1 << 62):  # 조각 경계에서 조금 겹친 것
                        continue
                    last[one.stream.index] = one.dts
                    one.stream = ways[one.stream.index]
                    new.mux(one)
                early = []
    finally:
        if chain.now:
            chain.now.close()


class Review:
    def __init__(self, client=None):
        self.client = client  # Gemini. 없으면 다시 만들기를 막는다
        self.building, self.writing, self.asking = threading.Lock(), threading.Lock(), threading.Lock()

    def folder(self, name):
        return server.OUT / name if name in results() else None

    def list(self):
        out = []
        for name in results():
            folder = server.OUT / name
            told, notes = rows(folder), read(folder / "review.json", {})
            out.append({"name": name, "time": (folder / "index.json").stat().st_mtime, "video": bool(segments(folder, False)),
                        "live": next((r["live"] for r in told if "live" in r), ""),
                        "told": sum("n" in r and r["result"] == "올림" for r in told),
                        "graded": sum(bool(x.get("verdict")) for x in notes.values())})
        return sorted(out, key=lambda x: -x["time"])

    def one(self, name):
        folder = self.folder(name)
        index = read(folder / "index.json") if folder else None
        if not index:
            return None
        told = rows(folder)
        lines = {}
        for r in told:
            if "n" in r and r.get("text") not in [x.get("text") for x in lines.setdefault(r["n"], [])]:  # 올린 뒤에 난 오류가 뒤에 더 적힐 수 있다
                lines[r["n"]].append(r)
        took = next((r for r in told if "live" in r), {})
        for b in index["buffers"]:
            some = lines.get(b["n"])  # 한 묶음에 해설이 여럿이면 나간 것을 앞세우고 글은 잇는다
            b["lines"] = some or []
            b["line"] = some and {**next((x for x in some if x["result"] == "올림"), some[0]), "text": " ".join(x["text"] for x in [y for y in some if y["result"] == "올림"] or some if x.get("text"))}
            b["answer"] = read(folder / f"{b['n']:03d}" / "answer.json")
        asked, notes = read(folder / "asked.json", {}), read(folder / "review.json")
        return {"name": name, "live": took.get("live", ""), "model": took.get("model") or asked.get("model", ""), "onair": bool(told), "duration": index["duration"],
                "video": bool(segments(folder, False)), "why": next((r["why"] for r in reversed(told) if r.get("result") == "멈춤"), ""),
                "buffers": index["buffers"], "notes": notes or {}, "broken": notes is None and (folder / "review.json").exists(),
                "guide": asked.get("guide") or vlm.GUIDE, "known": "guide" in asked, "ask": {"on": self.client is not None, "model": vlm.model()}}

    def video(self, name, mixed):
        """이어 붙인 영상을 만들고 경로를 준다. 이미 있으면 그 뒤에 조각이 늘었을 때만 새로 만든다."""
        folder = self.folder(name)
        files = segments(folder, mixed) if folder else []
        if not files:
            return None
        out = folder / "video" / ("mixed.mp4" if mixed else "plain.mp4")
        with self.building:
            newest = max(f.stat().st_mtime for f in files)
            if not out.is_file() or out.stat().st_mtime < newest:
                part = out.with_suffix(".part")
                try:
                    join(files, part)
                    os.utime(part, (newest, newest))  # 잇는 동안 온 조각은 다음에 열 때 넣는다
                    part.replace(out)
                except PermissionError:  # 옛것을 트는 중이라 바꾸지 못한다
                    part.unlink(missing_ok=True)
        return out if out.is_file() else None

    def made(self, name, mixed):
        """만들어 둔 영상. 방송 중에 트는 파일이 바뀌면 재생이 끊기므로 여기서는 새로 만들지 않는다."""
        folder = self.folder(name)
        file = folder and folder / "video" / ("mixed.mp4" if mixed else "plain.mp4")
        return file if file and file.is_file() else None

    def note(self, name, n, change):
        """묶음 하나의 평가를 고친다."""
        folder = self.folder(name)
        if not folder or not (folder / f"{n:03d}" / "bundle.json").is_file():
            return None
        with self.writing:
            file = folder / "review.json"
            notes = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}  # 깨진 파일을 덮어써 평가를 잃지 않는다
            one = notes.setdefault(str(n), {})
            change(one)
            part = file.with_suffix(".part")
            part.write_text(json.dumps(notes, ensure_ascii=False, indent=1), encoding="utf-8")
            part.replace(file)
        return one

    def again(self, name, n, which, guide):
        """같은 재료로 해설을 다시 받아 평가 옆에 남긴다. 방송에 나간 해설은 바뀌지 않는다."""
        folder = self.folder(name)
        self.note(name, n, lambda one: None)  # 저장할 수 없으면 돈을 쓰기 전에 멈춘다
        begun, got = time.monotonic(), {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "model": which, "guide": guide}
        try:
            said, got["memo"] = vlm.request(self.client, folder / f"{n:03d}", which, guide)
            got["say"], got["lines"] = vlm.whole(said), said
        except vlm.Failed as why:
            got["error"] = str(why)
        got["took"] = round(time.monotonic() - begun, 2)
        return self.note(name, n, lambda one: one.setdefault("tries", []).append(got))


class Desk(Page):
    def do_GET(self):
        if not self.safe():
            return self.answer(403, {"error": "허용하지 않는 요청입니다."})
        path, _, query = self.path.partition("?")
        ask = {k: v[0] for k, v in parse_qs(query).items()}
        review = self.server.review
        if path == "/":
            return self.answer(200, (HERE / "review.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/list.json":
            return self.answer(200, {"lives": review.list()})
        if path == "/one.json" and (one := review.one(ask.get("name", ""))):
            return self.answer(200, one)
        what = ask.get("name", ""), ask.get("sound") != "plain"
        if path == "/video" and (file := review.made(*what)):
            return self.part(file)
        if path == "/join.json":
            try:
                file = review.video(*what)
            except (OSError, ValueError, av.error.FFmpegError) as why:
                return self.answer(500, {"error": f"영상을 만들지 못했습니다: {type(why).__name__}"})
            if file:
                return self.answer(200, {"at": file.stat().st_mtime})
        if path.startswith("/out/"):
            name, _, rest = path[5:].partition("/")
            if file := find(unquote(name), unquote(rest)):
                return self.answer(200, file.read_bytes(), KINDS[file.suffix])
        self.answer(404, {"error": "없는 주소입니다."})

    def do_POST(self):
        size = self.headers.get("Content-Length", "")
        if not self.safe() or self.headers.get("Origin") != f"http://{self.headers.get('Host')}":
            return self.refuse(403, "이 화면에서 보낸 요청만 받습니다.")
        if self.path not in ("/note", "/again"):
            return self.refuse(404, "없는 주소입니다.")
        if not re.fullmatch(r"\d{1,6}", size, re.ASCII) or int(size) > 200_000:
            return self.refuse(413, "너무 큰 요청입니다.")
        self.connection.settimeout(60)
        try:
            ask = json.loads(self.rfile.read(int(size)))
            name, n = ask["name"], ask["n"]
            words = [ask.get(k, "") for k in ("verdict", "fixed", "why", "model", "guide")]
            if type(n) is not int or not isinstance(name, str) or not all(isinstance(x, str) and len(x) <= LONG for x in words):
                raise ValueError
        except (ConnectionError, TimeoutError):
            self.close_connection = True
            return None
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return self.answer(400, {"error": "읽을 수 없는 요청입니다."})
        verdict, fixed, why, which, guide = words
        try:
            if self.path == "/again":
                return self.again(name, n, which, guide)
            if verdict not in VERDICTS:
                return self.answer(400, {"error": "모르는 평가입니다."})
            one = self.server.review.note(name, n, lambda x: x.update(verdict=verdict, fixed=fixed.strip(), why=why.strip()))
        except (OSError, ValueError) as bad:
            return self.answer(500, {"error": f"저장하지 못했습니다: {type(bad).__name__}"})
        self.answer(200, one) if one is not None else self.answer(404, {"error": "없는 묶음입니다."})

    def again(self, name, n, which, guide):
        review = self.server.review
        folder = review.folder(name)
        if review.client is None:
            return self.answer(409, {"error": "Gemini가 꺼져 있습니다. review.py를 --vlm으로 켜 주세요."})
        if not folder or not (folder / f"{n:03d}" / "send.txt").is_file():
            return self.answer(404, {"error": "모델에 보낸 적이 없는 묶음입니다."})
        if not MODELS.fullmatch(which) or not guide.strip():
            return self.answer(400, {"error": "모델 이름과 지시문을 확인해 주세요."})
        if not review.asking.acquire(blocking=False):  # 두 번 눌러 돈이 두 번 나가지 않게 한다
            return self.answer(409, {"error": "앞의 답을 기다리는 중입니다."})
        try:
            self.answer(200, review.again(name, n, which, guide))
        finally:
            review.asking.release()


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # 윈도우에서는 켜 두면 같은 포트에 서버가 둘 떠도 오류가 안 난다
    daemon_threads = True

    def __init__(self, address, review):
        super().__init__(address, Desk)
        self.review = review


def main():
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--port", type=int, default=8850)
    ask.add_argument("--vlm", action="store_true", help="같은 재료로 해설을 다시 받을 수 있게 한다. 누를 때마다 화면이 구글로 전송되고 돈이 든다")
    ask = ask.parse_args()
    if ask.vlm and not vlm.has_key():
        raise SystemExit("환경변수 GEMINI_API_KEY가 없습니다. README의 'VLM 연결'을 봐 주세요.")
    try:
        one = Server(("127.0.0.1", ask.port), Review(vlm.connect() if ask.vlm else None))
    except OSError as why:
        raise SystemExit(f"{ask.port} 포트를 열지 못했습니다. 이미 켜 둔 서버가 있는지 확인해 주세요. ({why})")
    print(f"http://localhost:{ask.port}", flush=True)
    try:
        one.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
