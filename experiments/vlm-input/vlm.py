"""묶음 하나를 Google AI Studio(Gemini API)에 보내 해설을 받는다. server.py를 --vlm으로 켰을 때만 쓴다.

키는 환경변수 GEMINI_API_KEY(또는 GOOGLE_API_KEY)로만 받는다. 파일이나 명령줄에 적지 않는다.
"""

import base64
import json
import os
import re
import statistics
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Empty, Queue

import host as hosts

MODEL = "gemini-3.5-flash-lite"  # 환경변수 VLM_MODEL로 바꾼다
AGAIN = 6.0  # 이 안에 구글 쪽 오류로 실패하면 한 번만 다시 부른다. 더 늦으면 해설할 자리가 지나간다
HEDGE = 7.0  # 라이브에서 이 안에 답이 없으면 하나를 더 부른다
BAD = 3
TIMEOUT = 20.0  # 이보다 늦은 해설은 라이브에서 쓸 자리가 이미 지나갔다
# 생각을 거의 끄는 minimal을 받는 모델. 나머지는 low가 가장 낮다
QUICK = {"gemini-helium", "gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3-flash-preview"}
SAY = re.compile(r'"say"\s*:\s*\[')
PLACE = re.compile(r"\[프레임 ([\d.]+)초\]")
MOST = 3  # 묶음 하나의 해설 수. 목소리는 1분에 10번까지만 만들 수 있다(voice.py)
LINE = {"type": "object", "properties": {"at": {"type": "number"}, "text": {"type": "string"}, "heard": {"type": "boolean"}},
        "required": ["at", "text", "heard"]}
SHAPE = {"type": "object", "properties": {"say": {"type": "array", "items": LINE}, "memo": {"type": "string"}},
         "required": ["say", "memo"]}

GUIDE = (Path(__file__).parent / "guide.md").read_text(encoding="utf-8").strip()  # 해설 규칙. 요청마다 함께 보낸다. 고치면 다음 분석부터 쓴다


class Failed(Exception):
    """화면에 그대로 보여 줄 까닭. final이면 다시 불러도 같으므로 더 부르지 않는다. busy면 구글 쪽이 잠깐 바쁜 것이다. bad면 요청의 모양을 받지 않은 것이다."""

    def __init__(self, text, final=False, busy=False, bad=False):
        super().__init__(text)
        self.final, self.busy, self.bad = final, busy, bad


def wanted():
    return os.environ.get("VLM") == "gemini"


def has_key():
    return bool(os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"))


def model():
    return os.environ.get("VLM_MODEL") or MODEL


def parts(folder):
    """send.txt를 그대로 넘기되, [프레임 …초] 줄 바로 뒤에 그 그림을 끼운다."""
    one = json.loads((folder / "bundle.json").read_text(encoding="utf-8"))
    carried = (one["carried"] or {}).get("frames", [])
    files = {}  # 0.1초로 적으면 시각이 같은 프레임이 있을 수 있어 차례로 꺼낸다
    for f in [*carried, *(f for p in one.get("context") or [] for f in p["frames"]), *([one["before"]] if one["before"] else []), *one["frames"]]:
        files.setdefault(f"{f['t']:.1f}", []).append(f["file"])
    out, text = [], []
    for line in (folder / "send.txt").read_text(encoding="utf-8").splitlines():
        text.append(line)
        place = PLACE.fullmatch(line)
        if place and files.get(place[1]):
            image = (folder / files[place[1]].pop(0)).read_bytes()
            out.append({"type": "text", "text": "\n".join(text)})
            out.append({"type": "image", "mime_type": "image/jpeg", "data": base64.b64encode(image).decode()})
            text = []
    if text:
        out.append({"type": "text", "text": "\n".join(text)})
    return out


def connect(version=None):
    from google import genai
    from google.genai import types

    # 늦은 답은 쓸모가 없으므로 SDK가 스스로 다시 부르지 않게 한다
    client = genai.Client(http_options=types.HttpOptions(api_version=version or os.environ.get("VLM_VERSION") or None, retry_options=types.HttpRetryOptions(attempts=1)))
    client.interactions  # 처음 쓸 때 불러오는 데 1~4초가 걸려 첫 해설이 늦는다. 켜는 동안 미리 불러 둔다
    return client


def explain(why, which=None):
    """SDK 오류를 화면에 보여 줄 말로 바꾼다. 응답 내용은 담지 않는다."""
    code = getattr(why, "status_code", None) or getattr(why, "code", None)
    if code in (401, 403):
        return Failed("Gemini API 키가 맞지 않거나 권한이 없습니다.", True)
    if code == 404:
        return Failed(f"모델을 찾을 수 없습니다: {which or model()}", True)
    if code == 400:
        return Failed("Gemini가 요청을 받지 않았습니다(400). 이 모델이 지원하지 않는 설정일 수 있습니다.", bad=True)
    if code == 429:
        return Failed("Gemini 사용 한도를 넘었습니다.")
    if isinstance(code, int) and code >= 500:
        return Failed(f"구글 서버가 잠깐 바쁩니다({code}).", busy=True)
    if "Timeout" in type(why).__name__:
        return Failed(f"{TIMEOUT:.0f}초 안에 답이 오지 않았습니다.")
    return Failed(f"Gemini를 부르지 못했습니다: {type(why).__name__}{f' {code}' if code else ''}")


def race(call, hedge, limit, again, late, going=lambda: False):
    """call(남은 초)의 결과. hedge초 안에 오지 않으면 하나를 더 불러 먼저 온 것을 쓴다. 가끔 몇 배로 늦는 응답을 기다리지 않으려는 것이다.

    again(오류, 걸린 초)가 참이면 실패해도 한 번 더 부른다. 모두 합쳐 두 번까지만 부른다. going()이 참이면 이미 답이 나오는 중이라 더 부르지 않는다. late: limit초가 지났을 때의 말
    """
    box, begun, calls, running, fail = Queue(), time.monotonic(), 0, 0, None

    def go():
        try:
            box.put((True, call(limit - (time.monotonic() - begun))))
        except Exception as why:  # 부른 쪽이 받는다
            box.put((False, why))

    def more():
        nonlocal calls, running
        calls, running = calls + 1, running + 1
        threading.Thread(target=go, daemon=True).start()

    more()
    while running:
        spent = time.monotonic() - begun
        try:
            good, got = box.get(timeout=max(0.0, min(limit, hedge if calls == 1 else limit) - spent))
        except Empty:
            if calls > 1 or time.monotonic() - begun >= limit:
                raise Failed(late) from None
            if going():
                hedge = limit
            else:
                more()
            continue
        if good:
            return got
        running, fail = running - 1, got
        if getattr(got, "final", False):
            break
        if calls == 1 and again(got, time.monotonic() - begun):
            more()
    raise fail


def request(client, folder, which=None, guide=GUIDE, hedge=TIMEOUT, emit=None, host=None):
    """(해설 목록, 메모). host(진행자 사진)를 주면 셋째로 알아봤는지도 준다. which는 모델 이름이고, 없으면 model()을 쓴다. hedge는 급할 때만 준다. 하나를 더 부르면 요금도 더 든다.

    emit을 주면 해설 하나가 나올 때마다 부른다. 둘을 불렀으면 먼저 말하기 시작한 쪽만 쓰고, 그것이 끊기면 다음 것에서 그 뒤의 해설만 잇는다.
    """
    lead, told, lock = [], [], threading.Lock()

    def call(left):
        me, since = object(), None

        def first():
            nonlocal since
            if not lead:
                lead.append(me)
                since = max((x["at"] for x in told if x["at"] is not None), default=float("-inf"))
            if lead[0] is not me:
                raise Failed("다른 답을 먼저 썼습니다.")

        def mine(x):
            with lock:
                first()
                if since > float("-inf") and (x["at"] is None or x["at"] < since + 0.5):
                    return  # 끊긴 답에서 이미 말했다
                if x["heard"] or sum(not y["heard"] for y in told) < MOST:
                    told.append(x)
                    emit(x)

        try:
            got = once(client, folder, left, which or model(), guide, mine if emit else None, host)
        except Failed:
            with lock:
                if lead and lead[0] is me:
                    lead.clear()
            raise
        with lock:
            first()
        return got

    try:
        say, memo, *more = race(call, hedge, TIMEOUT, lambda why, spent: getattr(why, "busy", False) and spent <= AGAIN,
                         f"{TIMEOUT:.0f}초 안에 답이 오지 않았습니다.", lambda: bool(lead))
    except Failed:
        if not told:
            raise
        say, memo, more = told, "", []  # 말하다가 끊겼다. 이미 내보낸 해설은 살린다
    finally:
        with lock:
            lead[:] = [None]  # 늦게 온 것이 끝난 묶음에 끼어들지 않게 한다
    return (told or say), memo, *more


class Pieces:
    """나눠서 오는 JSON에서 다 쓴 해설을 하나씩 꺼낸다. 뒤에 오는 메모까지 기다리지 않으려는 것이다."""

    def __init__(self):
        self.text, self.at = "", None

    def add(self, more):
        self.text += more
        if self.at is None and (found := SAY.search(self.text)):
            self.at = found.end()
        got = []
        while self.at is not None:
            begin = next((i for i in range(self.at, len(self.text)) if self.text[i] not in " \r\n\t,"), None)
            if begin is None or self.text[begin] != "{":
                break
            try:
                one, self.at = json.JSONDecoder().raw_decode(self.text, begin)
            except ValueError:
                break
            got += tidy([one])
        return got


def once(client, folder, timeout, which, guide, emit=None, host=None):
    until, pieces = time.monotonic() + timeout, Pieces()
    named = host.line if host else lambda x: x
    try:
        got = client.interactions.create(
            model=which, system_instruction=guide, input=[*(host.parts() if host else ()), *parts(folder)],
            generation_config={"thinking_level": "minimal" if which in QUICK else "low"},
            response_format={"type": "text", "mime_type": "application/json", "schema": host.shape(SHAPE) if host else SHAPE},
            store=False,  # 그냥 두면 보낸 화면이 구글 서버에 저장된다
            timeout=timeout, **({"stream": True} if emit else {}))
        if emit:
            with got as events:
                for e in events:
                    if time.monotonic() > until:
                        raise TimeoutError
                    if e.event_type == "error":
                        raise Failed("구글 서버가 답을 하다가 멈췄습니다.", busy=True)
                    if e.event_type == "step.delta" and e.delta.type == "text":
                        for x in pieces.add(e.delta.text):
                            emit(named(x))
        said = json.loads(pieces.text if emit else got.output_text)
        return [named(x) for x in tidy(said["say"])], said["memo"].strip(), *([hosts.note(said.get("host"))] if host else [])
    except Failed:
        raise
    except (TypeError, ValueError, KeyError, AttributeError):
        raise Failed("Gemini의 답을 읽을 수 없습니다.") from None
    except Exception as why:  # SDK 오류 종류가 공개돼 있지 않아 상태 번호로 가른다
        raise explain(why, which) from why


def tidy(say):
    """빈 것을 빼고 말할 차례로 놓는다."""
    if isinstance(say, str):
        say = [{"at": None, "text": say}]
    got = [{"at": round(float(x["at"]), 2) if x.get("at") is not None else None, "text": x["text"].strip(), "heard": x.get("heard") is True, **({"host": x["host"]} if "host" in x else {})} for x in say]
    got = sorted((x for x in got if x["text"]), key=lambda x: x["at"] if x["at"] is not None else 0.0)
    kept = [x for x in got if not x["heard"]][:MOST]
    return [x for x in got if x["heard"] or x in kept]


def whole(got):
    """말할 해설들을 이은 글. 다음 요청의 지난 해설과 기록에 쓴다."""
    return " ".join(x["text"] for x in got if not x.get("heard"))


class Teller:
    flow = False  # 해설이 나오는 대로 하나씩 받을지. 바로 목소리로 바꿀 때만 켠다

    """묶음을 뒤에서 보내고, 온 답을 모아 둔다. Bundler는 한 줄기에서만 만져야 하므로 답은 take를 부른 쪽이 넣는다."""

    def __init__(self, out, call=None, host=None):
        self.out, self.box, self.waiting, self.answers, self.error, self.over, self.good, self.bad = out, Queue(), 0, 0, "", False, False, 0
        self.told = {}  # 묶음마다 먼저 나온 해설들
        if call is None:
            client = connect()
            call = lambda folder, emit: request(client, folder, hedge=self.hedge(), emit=emit, host=host)  # noqa: E731
        self.call, self.pool, self.took = call, ThreadPoolExecutor(6), deque(maxlen=10)

    def hedge(self):
        """늘 느린 모델에서 요청마다 두 번 부르지 않게, 평소보다 많이 늦을 때만 하나를 더 부른다."""
        return max(HEDGE, 1.5 * statistics.median(self.took)) if self.took else HEDGE

    def ask(self, done):
        """방금 끝난 묶음. 해설할 자리가 없는 묶음은 보내지 않는다."""
        if done and done["asked"] and self.over:  # 키가 틀렸으면 더 보내지 않는다. 보낸 것처럼 보이지 않게 적어 둔다
            (self.out / f"{done['n']:03d}" / "answer.json").write_text(
                json.dumps({"error": f"앞에서 난 오류 때문에 보내지 않았습니다: {self.error}", "unsent": True, "took": 0}, ensure_ascii=False), encoding="utf-8")
        elif done and done["asked"]:
            self.waiting += 1
            self.pool.submit(self.work, done["n"])

    def work(self, n):
        begun, got = time.monotonic(), None
        try:
            got = self.call(self.out / f"{n:03d}", (lambda x: self.box.put((n, x, round(time.monotonic() - begun, 2)))) if self.flow else None)
        except Failed as why:
            got = why
        except Exception as why:  # 여기서 놓치면 기다리는 쪽이 영영 모른다
            got = Failed(f"해설을 받다가 멈췄습니다: {type(why).__name__}")
        self.box.put((n, got, round(time.monotonic() - begun, 2)))

    def take(self, bundler, wait=0.0):
        """온 답을 묶음에 넣고 돌려준다. wait초까지 남은 답을 기다린다.

        답이 다 오기 전에 나온 해설은 {"line": 묶음, "k": 몇 번째, "new": [해설]}로 먼저 준다. 다 오면 {"answer": 묶음, ...}이고, 먼저 주지 않은 해설이 있으면 거기에도 new가 있다.
        """
        until, done = time.monotonic() + wait, []
        while self.waiting:
            try:
                n, got, took = self.box.get(timeout=max(0.0, until - time.monotonic())) if wait else self.box.get_nowait()
            except Empty:
                break
            if isinstance(got, dict):
                self.told.setdefault(n, []).append(got)
                done.append({"line": n, "k": len(self.told[n]), "new": [got], "took": took})
                continue
            self.waiting -= 1
            self.answers += 1
            told = self.told.pop(n, None)
            if isinstance(got, Failed):
                self.bad += got.bad
                bundler.failed(n)
                # 한 번도 되지 않고 세 번 거절되면 모델이 안 맞는 것이다. 묶음 하나의 그림이 문제일 수도 있어 한 번에 그만두지는 않는다
                self.error, self.over = str(got), self.over or got.final or self.bad >= BAD and not self.good
                (self.out / f"{n:03d}" / "answer.json").write_text(
                    json.dumps({"error": str(got), "took": took}, ensure_ascii=False), encoding="utf-8")
            else:
                self.error, self.good = "", True
                self.took.append(took)
                said = told or tidy(got[0])
                bundler.answer(n, whole(said), got[1], took, said, *got[2:])
            done.append({"answer": n, "took": took, **({"error": str(got)} if isinstance(got, Failed) else {"text": whole(said), "lines": said, **({} if told else {"new": said})})})
        return done

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)


def teller(out):
    """--vlm으로 켰으면 Teller, 아니면 None. 나중에 지시문을 고쳐도 알 수 있게, 쓴 모델과 지시문을 함께 남긴다."""
    if not wanted():
        return None
    host = hosts.taken()
    (out / "asked.json").write_text(json.dumps({"model": model(), "guide": GUIDE, **({"host": host.name} if host else {})}, ensure_ascii=False), encoding="utf-8")
    return Teller(out, host=host)
