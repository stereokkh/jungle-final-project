"""screen_text.py를 가짜 답과 작은 가짜 영상으로 시험한다. 구글에는 아무것도 보내지 않는다.

python test_screen_text.py
"""

import base64
import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

sys.dont_write_bytecode = True
import av  # noqa: E402
import numpy as np  # noqa: E402

import screen_text as S  # noqa: E402


def cue(i, start, end, text, kind="dialogue", **more):
    return {"id": i, "startMs": start, "endMs": end, "cueType": kind, "text": text} | more


def video(path):
    """10초짜리 영상. 1초마다 밝기가 20씩 올라서, 사진의 밝기로 어느 때의 화면인지 안다."""
    with av.open(str(path), "w") as box:
        track = box.add_stream("mpeg4", rate=10)
        track.codec_context.width, track.codec_context.height, track.codec_context.pix_fmt = 320, 180, "yuv420p"
        for n in range(100):
            for p in track.encode(av.VideoFrame.from_ndarray(np.full((180, 320, 3), 20 + n // 10 * 20, np.uint8), "rgb24")):
                box.mux(p)
        for p in track.encode():
            box.mux(p)


def tiles(body):
    """보낸 사진을 칸으로 나눠 칸마다 가운데 밝기를 잰다."""
    with av.open(io.BytesIO(base64.b64decode(body["input"][1]["data"]))) as box:
        img = next(box.decode(video=0)).to_ndarray(format="rgb24")
    tall = S.WIDE * 180 // 320
    return [int(img[y + tall // 2, x + S.WIDE // 2, 0]) for y in range(0, img.shape[0], tall) for x in (0, S.WIDE)]


sent, sure = [], {"다 있음": 0.97, "문턱": S.SURE, "바로 아래": S.SURE - 0.001, "요약": 0.2}

assert S.onscreen([]) == [] and S.onscreen([1]) == [False]  # 이웃이 없는 한 줄짜리는 숨기지 않는다
assert S.onscreen([0.1, 0.9, 0.1]) == [False, False, False]  # 홀로 높은 줄은 요약 자막이 말과 비슷한 것일 수 있다
assert S.onscreen([0.9, S.NEAR, 0.9, S.NEAR - 0.001, 0.9]) == [True, False, True, False, False]


def send(body, key, until):
    sent.append(body)
    text = body["input"][0]["text"].split('"')[1]
    if text == "막힘":
        return {"error": "HTTP 503", "again": 1}
    if text == "이상한 답":
        return {"reply": {"answers": {}}, "again": 0}
    return {"reply": {"answers": {"all": {"type": "noul", "noul": sure[text]}}, "usage": {"total_tokens": 1500}}, "again": 0}


S.Q.send = send
S.Q.note = lambda model, times: noted.append((model, times))
noted = []
with tempfile.TemporaryDirectory() as folder:
    clip, path = Path(folder, "가짜.mp4"), Path(folder, "track.json")
    video(clip)
    S.Q.G.KEY_FILE = Path(folder, "k.env")
    S.Q.G.KEY_FILE.write_text("GEMINI_API_KEY=abc", encoding="utf-8")
    before = {"schemaVersion": 1, "cues": [
        cue(1, 0, 2000, "다 있음"),  # 이웃(3번)이 요약이라 홀로 높은 줄이다
        cue(2, 500, 1500, "문 닫히는 소리", "sfx"),
        cue(3, 1500, 6500, "요약", onScreen=True),  # 전에 붙은 표시는 다시 물을 때 떼고 시작한다. 앞줄과 겹치고 4초가 넘는다
        cue(4, 6500, 7000, "문턱"),  # 바로 다음이 효과음이어도, 이웃은 다음 대사(6번)다
        cue(5, 6900, 7100, "쿵", "sfx"),
        cue(6, 7000, 7400, "바로 아래"),
        cue(7, 7500, 8000, "막힘"),
        cue(8, 8000, 8500, "다 있음"),  # 앞줄은 답을 못 받았고 뒷줄은 이상한 답이다
        cue(9, 8500, 9000, "이상한 답"),
        cue(10, 9500, 60000, "다 있음"),  # 영상보다 늦게 끝나는 줄. 사진을 다 못 모으므로 묻지 않고 그대로 낸다
    ]}  # fmt: skip
    path.write_text(json.dumps(before, ensure_ascii=False), encoding="utf-8")
    sys.argv, said = ["screen_text.py", str(clip), str(path)], io.StringIO()
    with redirect_stdout(said):
        S.main()
    after = json.loads(path.read_text(encoding="utf-8"))
    assert [c["id"] for c in after["cues"] if c.get("onScreen")] == [4], after  # 홀로 높은 줄, 문턱 바로 아래, 실패, 이상한 답, 묻지 못한 줄은 모두 낸다
    plain = [{k: v for k, v in c.items() if k != "onScreen"} for c in after["cues"]]
    assert plain == [{k: v for k, v in c.items() if k != "onScreen"} for c in before["cues"]]  # 글과 시각과 효과음 줄은 그대로다. 숨긴 줄도 파일에 남는다
    assert len(sent) == 7 and noted == [(S.Q.SHARP, 8)], (len(sent), noted)  # 효과음은 묻지 않는다. 장부에는 보내기 전에 대사 줄 수(8)를 적는다
    assert not list(Path(folder).glob("*.tmp"))
    assert "HTTP 503" in said.getvalue() and "1줄이 화면에 이미 있음" in said.getvalue(), said.getvalue()
    one, long = tiles(sent[0]), tiles(sent[1])
    assert len(one) == 4 and len(long) == 6, (one, long)  # 4초가 넘는 줄은 6장
    assert one == sorted(one) and long == sorted(long) and one[0] < one[-1] and long[-1] - long[0] >= 80, (one, long)  # 사진이 시간 순서대로 붙었다
    assert abs(long[0] - 40) < 8 and abs(long[-1] - 140) < 8, long  # 1.5초와 6.4초의 화면
print("통과")
