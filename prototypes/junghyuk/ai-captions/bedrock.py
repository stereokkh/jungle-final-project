"""구글 대신 AWS에 묻는다. 환경 변수 CAPTION_AI가 bedrock일 때만 쓴다. 키는 없고 서버의 AWS 권한으로 보낸다.

대사 받아쓰기는 Amazon Transcribe, 글과 사진을 보는 일은 Bedrock의 Claude Haiku 5.5다. 효과음은 묻지 않고 own_sfx.py가 이 컴퓨터에서 듣는다.
진짜 AWS(시드니)에서 5분 영상 한 편을 끝까지 만들어 봤다 (2027-01-01). Claude는 사용 권한이 없어 아직 진짜 답을 받아 보지 못했고, 서울 리전과 팀 서버에서도 아직 돌려 보지 않았다.
문서 (2026-12-30 확인):
https://docs.aws.amazon.com/transcribe/latest/dg/how-input.html
https://docs.aws.amazon.com/bedrock/latest/userguide/structured-output.html
https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-haiku-5-5.html
"""

import json
import os
import re
import tempfile
import threading
import time
import uuid
from pathlib import Path

import gemini as G

ON = os.environ.get("CAPTION_AI") == "bedrock"
REGION = os.environ.get("AWS_REGION") or "ap-northeast-2"
MODEL = "global.anthropic.claude-haiku-5-5"  # 서울에서는 global로만 부를 수 있다. 글과 사진이 서울 밖에서 처리될 수 있다
FOLDER = "captions-tmp/"  # 받아쓸 소리를 잠깐 두는 S3 폴더. 끝나면 지운다
PEOPLE = 10  # 가를 사람 수의 위쪽 끝. Transcribe는 2~30을 받는다
TRIES = 5  # 답이 안 오거나 붐빌 때 boto3가 묻는 횟수. 처음 것까지 센다
LAST = 75  # 그만 물을 때(CAPTION_UNTIL)가 지나고도 이미 물은 답을 기다리는 가장 긴 시간(초). caption_job.py가 단계를 끄기 15초 전이다
POLL, WAIT = 3, 900  # 받아쓰기가 끝났는지 보는 사이와 기다리는 가장 긴 시간(초)
SOON_MS, SOON_BYTES = (500, 3_600_000), 26_214_400  # 바로 받아쓰기(TranscribeAudio)가 받는 길이와, 소리를 요청에 바로 넣을 수 있는 크기(약 13분 39초). 더 크면 S3에 올려 둔 것을 읽게 한다
QUICK = "CAPTION_QUICK"  # 빠른 첫 자막을 쓸지 정하는 환경 변수. captions.sh on quick=off처럼 적는다
# 영상을 바꿔도 똑같이 실패하는 까닭들. 권한을 주거나 계정을 고쳐야 한다. 같은 뜻이라도 서비스마다 이름이 다르다
SETUP = {"AccessDeniedException", "AccessDenied", "UnrecognizedClientException", "ExpiredTokenException", "ExpiredToken", "InvalidAccessKeyId", "NoCredentialsError", "SubscriptionRequiredException"}
PASSING = {"ExpiredTokenException", "ExpiredToken", "NoCredentialsError"}  # 그 가운데 서버의 임시 권한이 새것으로 바뀌는 순간에 잠깐 날 수 있는 것
# 답의 틀. 새 틀마다 처음 한 번 90초까지 걸려서, 질문이 달라도 이 틀 하나만 쓴다
ROW = {"type": "object", "properties": {"question": {"type": "string"}, "option": {"type": "string"}, "percent": {"type": "integer"}}, "required": ["question", "option", "percent"], "additionalProperties": False}
SHAPE = {"type": "object", "properties": {"answers": {"type": "array", "items": ROW}}, "required": ["answers"], "additionalProperties": False}
SHUT = "Claude를 쓸 권한이 아직 없어 묻지 않음"
NEED_EAR = {"voice"}  # 들어야만 답할 수 있는 질문. Claude는 소리를 듣지 못해 묻지 않고 "모름"으로 둔다


def client(name: str, wait: int = 120, tries: int = TRIES):
    import boto3
    from botocore.config import Config

    return boto3.client(name, region_name=REGION, config=Config(connect_timeout=5, read_timeout=wait, retries={"mode": "standard", "total_max_attempts": tries}))


def why(e: Exception) -> str:
    """오류 이름만. 주소나 계정 번호가 들어 있는 글은 넘기지 않는다"""
    if type(e).__name__ == "S3UploadFailedError":  # boto3가 올리기 오류를 감싼다. 진짜 까닭은 그 안에 있다
        e = e.__context__ or e
    return (getattr(e, "response", None) or {}).get("Error", {}).get("Code") or type(e).__name__  # 답이 안 오거나 연결이 닫힌 오류는 response가 None이다


def stop(e: Exception) -> G.Stop:
    name = why(e)
    if name in SETUP:
        return G.Stop(f"AWS 권한이 없습니다: {name}", "server_setup", again=False)
    return G.Stop(f"AWS가 답하지 않았습니다: {name}", "ai_unavailable", again=True)


# 대사: Transcribe
def save_wav(sound: Path, out: Path) -> None:
    import shutil
    import wave

    with sound.open("rb") as f, wave.open(str(out), "wb") as w:
        w.setparams((1, 2, G.SR, 0, "NONE", ""))
        w.setnframes(sound.stat().st_size // 2)
        shutil.copyfileobj(f, _Frames(w), 1 << 20)


class _Frames:
    def __init__(self, w) -> None:
        self.write = w.writeframesraw


def read_words(answer: dict) -> list[dict]:
    """Transcribe의 답 → 단어들. 문장 부호는 앞 단어에 붙인다. 모양은 transcribe.py의 단어와 같다.

    예: "네"(0.5~0.8초, spk_0, 자신 0.98), "." → {"text": "네.", "startMs": 500, "endMs": 800, "speaker": "1-spk_0", "sure": 0.98}
    자신 값이 안 오면 sure는 None이고, 모르는 것으로 본다. 진짜 답 3,943낱말에는 그런 것이 없었다 (2027-01-02)
    """
    got = answer["results"]
    who = {i["start_time"]: i.get("speaker_label") for s in (got.get("speaker_labels") or {}).get("segments", []) for i in s.get("items", [])}
    words: list[dict] = []
    for item in got["items"]:
        text = item["alternatives"][0]["content"].strip()
        if item["type"] == "punctuation":
            if words:
                words[-1]["text"] += text
        elif text:
            name = item.get("speaker_label") or who.get(item["start_time"])  # 소리를 나누지 않으므로 사람 번호가 끝까지 같다
            words.append({"text": text, "startMs": round(float(item["start_time"]) * 1000), "endMs": round(float(item["end_time"]) * 1000), "speaker": f"1-{name}", "sure": None if (sure := item["alternatives"][0].get("confidence")) is None else float(sure)})
    return words


SHAKY, ENOUGH = 0.77, 30  # 낱말의 자신 값 평균이 이보다 낮으면 잘못 들은 곳이 많은 영상이다. 정답이 있는 15편에서 맞은 글자가 80%가 안 되는 3편만 이 아래였다 (2027-01-01). 낱말이 적으면 평균이 흔들려서 따지지 않는다


def shaky(words: list[dict]) -> bool:
    """Transcribe가 스스로 자신 없어 한 영상인지. 여럿이 겹쳐 떠드는 게임 방송이나 사투리가 그렇다"""
    sure = [w["sure"] for w in words if w.get("sure") is not None]
    return len(sure) >= ENOUGH and sum(sure) / len(sure) < SHAKY


LOST, LOST_RUN = 0.1, 2  # 자신 값이 이보다 낮은 말이 이만큼 이어지면 지어낸 말로 본다. 정답이 있는 15편에서 두 곳이었고 15자 중 2자만 맞았다. 하나씩은 맞은 글자가 많아서 빼지 않는다 (2027-01-02)


def heard(words: list[dict]) -> list[dict]:
    """Transcribe도 못 믿겠다고 한 말이 이어진 곳을 뺀다. 외치거나 징징대는 말을 못 알아듣고 소리가 비슷한 딴말을 적은 것이다

    예: "저기요."(0.01) "오빠요."(0.00) "보고해."(0.07) → 셋 다 뺌. "빅웨이브" 대신 "비계부와"(0.07) 하나만 낮으면 그대로 둠
    절반 넘게 사라지면 하나도 빼지 않는다. 말이 몇 마디뿐인 영상이거나 AWS의 답이 달라진 것이라, 자막이 비는 쪽이 더 나쁘다. 34편에서 가장 많이 뺀 것이 10낱말 중 3개였다 (2027-01-02)
    빼면 남은 낱말의 평균이 올라가므로, 자신 없어 한 영상인지는 빼기 전에 정해 shaky로 적어 둔다.
    """
    mark = {"shaky": True} if shaky(words) else {}
    out, run = [], []
    for w in [*words, None]:
        if w and w["sure"] is not None and w["sure"] < LOST:
            run.append(w)
            continue
        out += (run if len(run) < LOST_RUN else []) + ([w] if w else [])
        run = []
    return [w | mark for w in (out if len(out) * 2 >= len(words) else words)]


PAUSE = 300  # 마침표가 없어도 이만큼(ms) 쉬면 다른 사람이 말하기 시작할 수 있다. 맞게 바뀐 자리는 모두 마침표가 있거나 이보다 오래 쉬었다


def one_voice(words: list[dict]) -> list[dict]:
    """문장 도중에 바뀐 사람 번호를, 그 문장을 더 오래 말한 사람의 것으로 맞춘다.

    Transcribe는 사람이 바뀐 자리를 말과 따로 찾아서, 번호가 한두 낱말 늦거나 이르게 바뀐다. 그대로 두면 한 문장이 둘로 잘리고 딴 사람의 말로 읽힌다.
    예: "좋아합니다."(1) "그러면"(1) "내일 만날까요?"(0) → "좋아합니다."(1) "그러면 내일 만날까요?"(0)
    """
    out, row = [], []
    for w, after in zip(words, [*words[1:], None]):
        row.append(w)
        said = w["text"].endswith((".", "?", "!")) or (after and after["speaker"] != w["speaker"] and len(w["text"]) > 1 and w["text"].endswith(("요", "다", "까", "죠")))  # 마침표가 빠졌어도 말이 끝난 것으로 보이면 그대로 둔다
        if after and not said and after["startMs"] - w["endMs"] < PAUSE:
            continue
        long: dict[str, int] = {}
        for x in row:
            long[x["speaker"]] = long.get(x["speaker"], 0) + x["endMs"] - x["startMs"] - 10**9 * x["speaker"].endswith("None")  # 번호가 없는 낱말은 옆말을 따라간다
        who = max(long, key=long.get)
        out, row = out + [x | {"speaker": who} for x in row], []
    return out


def fetch(url: str) -> dict:
    """받아쓴 글. Transcribe가 준 15분짜리 주소다. 잠깐 끊긴 것 때문에 다 받아쓴 것을 돈을 내고 다시 하지 않게 두 번 더 해 본다"""
    from urllib.request import urlopen

    for wait in (1, 4, None):
        try:
            with urlopen(url, timeout=60) as reply:
                return json.loads(reply.read())
        except Exception:  # noqa: BLE001
            if wait is None:
                raise
            time.sleep(wait)


def tidy(what: str, clear) -> None:
    """AWS에 남은 것을 지운다. 지우지 못했다고 다 받은 글까지 버리지 않는다"""
    try:
        clear()
    except Exception as e:  # noqa: BLE001
        print(f"{what} AWS에서 지우지 못함:", why(e), flush=True)


def read_soon(items: list[dict]) -> list[dict]:
    """TranscribeAudio의 답 → 단어들. 모양은 read_words와 같고, 이 방식은 자신 값을 주지 않아 sure가 없다.

    예: "네"(0.5~0.8초, spk_0), "." → {"text": "네.", "startMs": 500, "endMs": 800, "speaker": "1-spk_0"}
    """
    words: list[dict] = []
    for i in items:
        if "StartTime" in i:
            words.append({"text": i["Content"].strip(), "startMs": round(i["StartTime"] * 1000), "endMs": round(i["EndTime"] * 1000), "speaker": f"1-{i.get('SpeakerLabel')}"})
        elif words:  # 문장 부호에는 시각이 없다
            words[-1]["text"] += i["Content"].strip()
    return [w for w in words if w["text"]]


def quick_most() -> int:
    """빠른 첫 자막을 쓰는 가장 긴 영상(ms). 안 쓰면 0. 받아쓰기 값이 두 배가 되므로 끄거나 긴 영상만 뺄 수 있게 한다.

    안 적음, on → 1시간(받아 주는 가장 긴 길이), 15 → 15분, off → 0. 잘못 적으면(예: 15분, flase) 돈이 안 드는 쪽인 0으로 본다. 어떻게 읽었는지는 켤 때 ready가 알려 준다
    """
    said = os.environ.get(QUICK, "").strip().lower()
    if said in ("", "on"):
        return SOON_MS[1]
    return min(int(said) * 60_000, SOON_MS[1]) if re.fullmatch("[0-9]{1,4}", said) else 0


def quick(media: dict, long: int, soon, over: threading.Event) -> None:
    """같은 소리를 답이 빠른 TranscribeAudio로도 받아써서, 아래 words보다 먼저 오면 soon(단어들)을 부른다. 보는 사람이 첫 자막을 덜 기다리게 하는 일이라, 무엇이 잘못돼도 알리기만 한다.

    9~10분 영상의 답이 7~10초에 왔다. words의 방식은 66초였다 (노트북에서 시드니로, 2027-01-02). 서울 리전에서는 아직 재지 않았다.
    마지막 자막에는 쓰지 않는다. 정답이 있는 15편에서 맞은 글자는 비슷했지만(84.2 → 85.0%) 사투리 두 편이 3%씩 낮아졌고, 자신 값이 없어 잘못 들은 말을 가려낼 수 없다.
    """
    log, got = G.log, None
    try:
        got = client("transcribe", wait=300, tries=1).transcribe_audio(Media=media, Language="ko", ShowSpeakerLabels=True, MaxSpeakerLabels=PEOPLE)  # 다시 보내면 돈이 또 들어서 한 번만 보낸다
        if not over.is_set():
            soon(one_voice(read_soon(got["TranscriptResponse"]["Results"]["Items"])))
    except Exception as e:  # noqa: BLE001
        print("빠른 첫 자막 없이 이어서 함:", why(e), flush=True)
    if got and log:
        log("amazon-transcribe-sync", {"audio_ms": long}, True)


def words(sound: Path, soon=None) -> list[dict]:
    """소리 전체를 한 번에 받아쓴 단어들. 소리는 S3에 잠깐 올렸다가, 실패해도 지운다. soon을 주면 빠른 답이 먼저 왔을 때 부른다(quick)"""
    bucket, name = os.environ.get("MEDIA_BUCKET"), f"captions-{uuid.uuid4().hex}"
    if not bucket:
        raise G.Stop("MEDIA_BUCKET이 없습니다.", "server_setup", again=False)
    key, long, state = f"{FOLDER}{name}.wav", sound.stat().st_size // 2 * 1000 // G.SR, None
    media, over = {"MediaFileUri": f"s3://{bucket}/{key}"}, threading.Event()
    if not SOON_MS[0] <= long <= quick_most():
        soon = None
    try:
        s3, ear = client("s3"), client("transcribe")
        try:
            with tempfile.TemporaryDirectory(dir=G.DATA) as folder:
                save_wav(sound, Path(folder, "sound.wav"))
                s3.upload_file(str(Path(folder, "sound.wav")), bucket, key)
                if soon and Path(folder, "sound.wav").stat().st_size <= SOON_BYTES:
                    media = {"MediaBytes": Path(folder, "sound.wav").read_bytes()}
            try:
                ear.start_transcription_job(
                    TranscriptionJobName=name, LanguageCode="ko-KR", MediaFormat="wav", Media={"MediaFileUri": f"s3://{bucket}/{key}"},
                    Settings={"ShowSpeakerLabels": True, "MaxSpeakerLabels": PEOPLE},
                )  # fmt: skip
            except ear.exceptions.ConflictException:
                pass  # 답을 못 받아 boto3가 다시 보냈는데 앞의 것이 이미 들어가 있다. 이름은 한 번만 쓰므로 우리 것이다
            if soon:
                threading.Thread(target=quick, args=(media, long, soon, over), name="quick", daemon=True).start()
                del media  # 소리를 램에 오래 두지 않는다
            until, state = time.monotonic() + WAIT, "IN_PROGRESS"
            while True:
                job = ear.get_transcription_job(TranscriptionJobName=name)["TranscriptionJob"]
                state = job["TranscriptionJobStatus"]
                if state in ("COMPLETED", "FAILED"):
                    break
                if time.monotonic() > until:
                    raise G.Stop("받아쓰기가 끝나지 않았습니다.", "ai_unavailable", again=True)
                time.sleep(POLL)
            if state == "FAILED":
                raise G.Stop(f"받아쓰기에 실패했습니다: {job.get('FailureReason')}", "ai_unavailable", again=True)
            return one_voice(heard(read_words(fetch(job["Transcript"]["TranscriptFileUri"]))))
        finally:
            over.set()
            tidy("받아쓸 때 올린 소리를", lambda: s3.delete_object(Bucket=bucket, Key=key))
            if state in ("COMPLETED", "FAILED"):  # 받아쓴 글이 AWS에 90일 남지 않게 한다. 아직 하는 중인 것은 AWS가 지워 주지 않는다
                tidy("받아쓴 글을", lambda: ear.delete_transcription_job(TranscriptionJobName=name))
            if state and G.log:  # 글을 못 받았어도 받아썼으면 돈이 든다
                G.log("amazon-transcribe", {"audio_ms": long if state == "COMPLETED" else None}, state == "COMPLETED")
    except G.Stop:
        raise
    except Exception as e:  # noqa: BLE001
        raise stop(e) from None


def ready() -> None:
    """켜기 전에 AWS가 되는지 본다(worker.py check). 대사에 쓰는 것이 막혔으면 멈추고, Claude가 막힌 것은 알리기만 한다. 받아쓰기는 시키지 않고 Claude에게만 한 번 짧게 묻는다"""
    global closed_until
    closed_until = 0.0  # 조금 전에 거절됐어도 지금 되는지 본다
    at = {"Bucket": os.environ.get("MEDIA_BUCKET"), "Key": f"{FOLDER}check-{uuid.uuid4().hex}"}
    try:
        s3, ear = client("s3"), client("transcribe")
        s3.put_object(**at, Body=b"check")
        s3.get_object(**at)
        s3.delete_object(**at)
        try:
            ear.get_transcription_job(TranscriptionJobName="captions-check")
        except (ear.exceptions.BadRequestException, ear.exceptions.NotFoundException):
            pass  # 그런 일이 없다고 답하면 권한은 있는 것이다
    except Exception as e:  # noqa: BLE001
        raise SystemExit(f"{stop(e)}" + " captions.sh allow-bedrock을 먼저 해요" * (why(e) in SETUP)) from None
    print("대사 받아쓰기(S3, Transcribe): 돼요", flush=True)
    name, most = "BadRequestException", quick_most() // 60_000  # 소리가 아니라고 답하면 권한은 있는 것이다
    if not most:
        print(f"빠른 첫 자막(TranscribeAudio): 껐어요({QUICK}={os.environ[QUICK]}). 첫 자막이 1분쯤 뒤에 나와요", flush=True)
    else:
        try:
            ear.transcribe_audio(Media={"MediaBytes": b"check"}, Language="ko")
        except Exception as e:  # noqa: BLE001
            name = why(e)
        print("빠른 첫 자막(TranscribeAudio):", f"돼요. {most}분까지인 영상에 써요" if name == "BadRequestException" else f"안 돼요({name}). 첫 자막이 1분쯤 뒤에 나와요" + ". captions.sh allow-bedrock을 다시 하면 빨라져요" * (name in SETUP), flush=True)
    got = judge({"input": [{"type": "text", "text": "1 + 1 = 2"}], "questions": {"see": {"type": "noul", "instructions": "This is correct."}}})
    print("이름표와 번역(Claude):", "돼요" if "reply" in got else f"안 돼요({got['error']}). 대사와 효과음은 그래도 나와요", flush=True)


# 글과 사진: Claude
def late() -> bool:
    """다듬기 한 단계에 쓸 시간을 다 썼는지. caption_job.py는 10분이 지난 단계를 꺼 버리고, 그러면 그 단계에서 만든 노래 표시까지 사라진다.

    Claude가 붐비면 한 번 막힐 때마다 boto3가 7초쯤 다시 해 봐서, 말하는 사람이 80번 바뀌는 영상은 10분을 다 쓴다. 그래서 끄기 조금 전부터는 묻지 않고 그때까지 만든 것을 적는다.
    막힌 횟수로 정하지 않는다. 잠깐 붐비면 풀리는 대로 다음 줄부터 답을 받는다. 권한이 없는 것은 기다려도 안 풀려서 따로 본다(shut).
    """
    until = os.environ.get("CAPTION_UNTIL")
    return bool(ON and until) and time.time() > float(until)


HOLD = 600  # 권한이 없다고 거절되면 이만큼(초)은 묻지 않는다. 다듬기 한 단계의 가장 긴 시간이라, 한 단계는 한 번만 거절당한다
closed_until = 0.0


def shut() -> bool:
    """Claude를 쓸 권한이 없어서 물어도 소용없는 동안인지. 화면을 꺼내기 전에 본다.

    막혀 있어도 줄마다 화면을 영상에서 꺼내 보내고 거절당하느라 영상 한 편에 60번쯤을 헛되이 물었다(다섯 편에 308번, 2027-01-02).
    단계마다 프로그램을 새로 켜서 다음 단계와 다음 영상은 다시 한 번 물어본다. 그래서 권한이 열리면 켜고 끄지 않아도 저절로 답을 받는다.
    """
    return ON and time.monotonic() < closed_until


def in_time(ask):
    """ask의 답을 단계가 꺼지기 전까지만 기다린다. 늦으면 TimeoutError다.

    AWS가 답하지 않으면 boto3는 120초씩 다섯 번 물어서, 그대로 두면 단계가 꺼지고 그 단계에서 만든 것이 모두 사라진다.
    120초를 줄이지는 않는다. 새 틀은 처음 한 번 90초까지 걸려서 AWS 문서가 120초 넘게 기다리라고 한다 (2027-01-02 확인).
    """
    until, got = os.environ.get("CAPTION_UNTIL"), []
    if not until:
        return ask()

    def run() -> None:
        try:
            got.append((ask(), None))
        except Exception as e:  # noqa: BLE001
            got.append((None, e))

    one = threading.Thread(target=run, daemon=True)  # daemon이라 늦은 답이 남아 있어도 프로그램은 끝난다
    one.start()
    one.join(max(0, float(until) + LAST - time.time()))
    if not got:
        raise TimeoutError
    reply, e = got[0]
    if e:
        raise e
    return reply


def _claude(content: list[dict], shape: dict) -> tuple[str, dict]:
    global closed_until
    if late():
        raise G.GeminiError("시간이 다 되어 Claude에게 묻지 않음")
    if shut():
        raise G.GeminiError(SHUT)
    body = {
        "anthropic_version": "bedrock-2023-05-31", "max_tokens": 16000, "messages": [{"role": "user", "content": content}],
        "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": shape}},
    }  # fmt: skip
    try:
        reply = json.loads(in_time(lambda: client("bedrock-runtime").invoke_model(modelId=MODEL, body=json.dumps(body, ensure_ascii=False))["body"].read()))
    except Exception as e:  # noqa: BLE001
        closed_until = time.monotonic() + HOLD if why(e) in SETUP - PASSING else 0.0
        G.spent(MODEL, None)
        raise G.GeminiError(f"AWS: {why(e)}") from None
    used = reply.get("usage", {})
    usage = {"total_input_tokens": used.get("input_tokens", 0), "total_output_tokens": used.get("output_tokens", 0)}
    usage["total_tokens"] = sum(usage.values())
    G.spent(MODEL, {"usage": usage})
    if reply.get("stop_reason") != "end_turn":  # 거절했거나 답이 잘렸다
        raise G.GeminiError(f"답이 끝까지 오지 않음: {reply.get('stop_reason')}")
    return next((b["text"] for b in reversed(reply["content"]) if b["type"] == "text"), ""), usage


def parts(body: dict) -> tuple[list[dict], bool]:
    """구글 요청의 글과 사진 → (Claude가 받는 모양, 뺀 소리가 있는지)"""
    out, deaf = [], False
    for p in body["input"]:
        if p["type"] == "text":
            out.append({"type": "text", "text": p["text"]})
        elif p["type"] == "image":
            out.append({"type": "image", "source": {"type": "base64", "media_type": p["mime_type"], "data": p["data"]}})
        else:
            deaf = True
    return out, deaf


def judge(body: dict) -> dict:
    """quick_sfx.send 대신. 보기마다 확률을 주는 구글 모델의 답을 Claude에게 퍼센트로 받아 같은 모양으로 바꾼다.

    예: {"see": {"type": "noul"}} → {"reply": {"answers": {"see": {"noul": 0.8}}}}
    Claude의 퍼센트는 구글의 확률과 뜻이 다르다. 0.5 같은 기준값은 진짜 답을 보고 다시 정해야 한다.
    """
    content, deaf = parts(body)
    asks = {k: q for k, q in body["questions"].items() if not (deaf and k in NEED_EAR)}
    options = lambda q: q["criteria"] if q["type"] == "choice" else {"true": ""}  # noqa: E731
    lines = [f"[{k}] {q['instructions']}\n" + "\n".join(f"- {o}: {t}" if t else f"- {o}" for o, t in options(q).items()) for k, q in asks.items()]
    lead = "Answer every question below. For each option, give the percent chance (0-100) that it is right. Percents of one question with several options add up to 100. Use the exact names in brackets and before the colons."
    note = " No sound is attached. Where a question mentions a sound, judge from the text and the frames." if deaf else ""
    usage = {"total_input_tokens": 0, "total_output_tokens": 0, "total_tokens": 0}
    rows: list[tuple[str, str, float]] = []
    if asks:
        try:
            text, usage = _claude([*content, {"type": "text", "text": f"{lead}{note}\n\n" + "\n\n".join(lines)}], SHAPE)
            rows = [(r["question"].strip("[] "), r["option"].strip("-: "), min(100, max(0, r["percent"])) / 100) for r in json.loads(text)["answers"]]  # 이름을 "[see]"처럼 꾸며 적어도 읽는다
        except (G.GeminiError, ValueError, KeyError, TypeError, AttributeError) as e:
            return {"error": str(e) or type(e).__name__, "again": 0}
    got = {(question, option): percent for question, option, percent in rows}
    answers = {}
    for k, q in body["questions"].items():
        if k not in asks:
            answers[k] = {"probabilities": {o: 1 / len(q["criteria"]) for o in q["criteria"]}}
        elif q["type"] == "choice":
            odds = {o: got.get((k, o), 0) for o in q["criteria"]}
            if not sum(odds.values()):
                return {"error": f"답이 빠짐: {k}", "again": 0}
            answers[k] = {"probabilities": {o: x / sum(odds.values()) for o, x in odds.items()}}
        elif (k, "true") in got:
            answers[k] = {"noul": got[k, "true"]}
        else:
            return {"error": f"답이 빠짐: {k}", "again": 0}
    return {"reply": {"answers": answers, "usage": usage}, "again": 0}


def closed(shape: dict) -> dict:
    """Bedrock은 틀의 object마다 additionalProperties: false를 적어야 받는다"""
    out = {k: closed(v) if isinstance(v, dict) else v for k, v in shape.items()}
    return out | {"additionalProperties": False} if shape.get("type") == "object" else out


def write(body: dict, read) -> dict:
    """gemini.ask 대신. 정한 틀로 글을 쓰게 한다(번역). 답은 구글의 답과 같은 모양이고, read가 읽지 못하면 GeminiError다"""
    begin = time.perf_counter()
    text, usage = _claude(parts(body)[0], closed(body["response_format"]["schema"]))
    reply = {"status": "completed", "steps": [{"type": "model_output", "content": [{"type": "text", "text": text}]}], "usage": usage}
    read(reply)
    return {"reply": reply, "seconds": time.perf_counter() - begin}
