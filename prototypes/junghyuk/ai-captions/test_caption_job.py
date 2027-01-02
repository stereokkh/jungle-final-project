"""caption_job.py 시험. 구글 대신 이 PC에 띄운 흉내 서버에 보낸다."""

import json
import os
import sys
import tempfile
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

sys.dont_write_bytecode = True
os.environ.pop("GEMINI_API_KEY", None)  # 컴퓨터에 키가 정해져 있어도 시험은 가짜 키 파일을 읽는다
import caption_job as J
import quick_sfx as Q

G = J.G
how, hits = {"all": "ok"}, []


class Google(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        hits.append(body["model"])
        code, text = 200, {"status": "completed", "usage": {"total_input_tokens": 10, "total_output_tokens": 1}}
        if how["all"] == "day":
            code, text = 429, {"error": {"message": "Quota exceeded, limit: 300 requests per day"}}
        elif how["all"] == "busy":
            code, text = 503, {"error": {"message": "overloaded"}}
        data = json.dumps(text).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


server = ThreadingHTTPServer(("127.0.0.1", 0), Google)
threading.Thread(target=server.serve_forever, daemon=True).start()


def sound(path: Path, seconds: int) -> Path:
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, G.SR, 0, "NONE", ""))
        f.writeframes(bytes(G.SR * 2 * seconds))
    return path


with tempfile.TemporaryDirectory() as folder:
    G.DATA, G.CACHE, G.KEY_FILE, Q.OUT = Path(folder, "d"), Path(folder, "c"), Path(folder, "k.env"), Path(folder, "q")
    G.KEY_FILE.write_text("GEMINI_API_KEY=abc", encoding="utf-8")
    G.URL, G.WAITS, Q.rest, J.BEAT = f"http://127.0.0.1:{server.server_port}/x", (0.01, 0.01), lambda: 0, 0.05
    quiet, calls, beats = sound(Path(folder, "quiet.wav"), 20), [], []
    keep, J.V.swift = J.V.swift, lambda *_, **__: time.sleep(0.3) or {"rows": [], "errors": [], "spent": 0}
    go = lambda video, **more: J.run(video, "v_1", "드라마", beat=lambda: beats.append(1), log=lambda *a: calls.append(a), **more)  # noqa: E731

    got = go(quiet)  # 말도 효과음도 없는 영상은 실패가 아니라 0줄이다
    assert got["track"]["cues"] == [] and got["track"]["videoId"] == "v_1" and len(beats) >= 3, got
    assert calls == [("gemini-transcribe-1", {"total_input_tokens": 10, "total_output_tokens": 1}, True)], calls
    order, real = [], J.polish  # first를 주면 처음 자막을 먼저 넘기고, 다듬은 파일을 돌려준다
    J.polish = lambda video, out, category: (order.append("다듬기"), out.write_text(json.dumps({"videoId": "v_1", "cues": [], "polished": True}), encoding="utf-8"))
    got = go(quiet, first=lambda t: order.append(t["videoId"]))
    assert order == ["v_1", "다듬기"] and got["track"]["polished"], (order, got)
    faces, J.steps = J.steps, lambda video, out, todo: order.append(todo[0][0])  # better를 주면 얼굴 자리를 찾기 전에 다듬은 자막을 먼저 넘긴다
    order.clear()
    got = go(quiet, first=lambda t: order.append("처음"), better=lambda t: order.append(t["polished"]))
    assert order == ["처음", "다듬기", True, "speaker_spot.py"] and got["track"]["polished"], (order, got)
    J.steps = faces
    kinds, plain = [], J.V.swift  # 먹방으로 보이면 다듬기에도 효과음을 내지 않는 규칙을 넘긴다
    J.polish = lambda video, out, category: kinds.append(category)
    for eats in (True, False):
        J.V.swift = lambda *_, eats=eats, **__: {"rows": [], "errors": [], "spent": 0, "meal": eats}
        go(quiet, first=lambda t: None)
    J.V.swift = plain
    assert kinds == ["요리", "드라마"], kinds
    # 처음 자막도 다듬은 자막도 단어의 시각이 줄 안에 있게 넘긴다. 다듬기가 읽는 파일은 원래 시각 그대로다
    odd = {"videoId": "v_1", "cues": [{"cueType": "dialogue", "text": "네", "startMs": 1000, "endMs": 2000, "words": [{"text": "네", "startMs": 200, "endMs": 1300}]}]}
    make, J.D.make = J.D.make, lambda job: Path(job["out"]).write_text(json.dumps(odd), encoding="utf-8")
    seen, J.polish = [], lambda video, out, category: seen.append(json.loads(out.read_text(encoding="utf-8")))
    got = go(quiet, first=seen.append)
    assert [t["cues"][0]["words"][0]["startMs"] for t in (*seen, got["track"])] == [1000, 200, 1000], (seen, got)
    assert [t["cues"][0]["endMs"] for t in (*seen, got["track"])] == [2800, 2000, 2800], (seen, got)  # 내보내는 자막만 더 오래 남고, 파일은 그대로다
    J.D.make = make
    J.polish = real
    given, start = [], J.subprocess.run  # 처음에 꺼낸 소리를 남겨 두고 다듬는 단계마다 그것을 넘긴다

    def steps(words, **k):
        if "env" not in k:  # 소리 꺼내기
            return start(words, **k)
        given.append(Path(k["env"]["CAPTION_SOUND"]).stat().st_size)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    J.subprocess.run = steps
    assert "track" in go(quiet, first=lambda t: None)
    J.subprocess.run = start
    assert given and set(given) == {G.SR * 2 * 20}, given
    keep_file = Path(folder, "keep.json")
    keep_file.write_text("{}", encoding="utf-8")
    J.polish(Path(folder, "없는영상.mp4"), keep_file)  # 다듬기가 실패해도 처음 자막 파일은 그대로다
    assert keep_file.read_text(encoding="utf-8") == "{}"
    calls.clear()
    assert "track" in go(quiet) and calls == []  # 저장된 답을 다시 쓰면 비용으로 적지 않는다

    broken = Path(folder, "b.mp4")
    broken.write_bytes(b"not a video")
    got = go(broken)
    assert got["error"]["code"] == "bad_video" and got["again"] is False and folder not in got["error"]["message"], got

    how["all"], before = "day", len(hits)  # 하루 한도는 다시 보내지 않고 바로 끝낸다
    got = go(sound(Path(folder, "a.wav"), 21))
    assert got["error"]["code"] == "ai_daily_limit" and got["again"] is False and len(hits) == before + 1 and calls[-1][2] is False, got
    how["all"] = "busy"
    got = go(sound(Path(folder, "a.wav"), 22))
    assert got["error"]["code"] == "ai_unavailable" and got["again"] is True and calls[-1][1] is None, got
    how["all"] = "ok"

    J.V.swift = lambda *_, **__: (_ for _ in ()).throw(G.stop_for("효과음", ["HTTP 429: 10000 requests per day"]))  # 효과음 쪽 갈래에서 난 까닭도 남는다
    got = go(quiet)
    assert got["error"]["code"] == "ai_daily_limit" and got["again"] is False, got
    for why, code in (("HTTP 403: PERMISSION_DENIED", "server_setup"), ("HTTP 400: API key not valid", "server_setup"), ("HTTP 400: bad request", "ai_unavailable"), ("HTTP 503: busy", "ai_unavailable")):
        assert G.stop_for("효과음", [why]).code == code, why  # 키가 막힌 것은 영상 탓이 아니다
    J.V.swift = lambda *_, **__: 1 / 0
    assert go(quiet)["again"] is True
    J.V.swift = keep
    assert "track" in J.run(quiet, "v_1", "요리")  # 요리는 효과음을 묻지 않아 흉내 서버로도 끝까지 간다
    G.KEY_FILE.unlink()
    got = go(quiet)
    assert got["error"]["code"] == "server_setup" and got["again"] is False, got
    count = len(beats)
    time.sleep(0.2)
    assert len(beats) == count and G.log is None and not list(G.DATA.glob("tmp*"))  # 끝나면 신호를 멈추고 잠깐 쓴 파일을 지운다
print("모두 통과")
