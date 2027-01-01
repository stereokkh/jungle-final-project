"""구글 대신 AWS에 묻는다. 환경 변수 CAPTION_AI가 bedrock일 때만 쓴다. 키는 없고 서버의 AWS 권한으로 보낸다.

대사 받아쓰기는 Amazon Transcribe, 글과 사진을 보는 일은 Bedrock의 Claude Haiku 5.5다. 효과음은 묻지 않고 own_sfx.py가 이 컴퓨터에서 듣는다.
문서 (2026-12-30 확인, 진짜 AWS에는 아직 보내지 않았다):
https://docs.aws.amazon.com/transcribe/latest/dg/how-input.html
https://docs.aws.amazon.com/bedrock/latest/userguide/structured-output.html
https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-anthropic-claude-haiku-5-5.html
"""

import json
import os
import tempfile
import time
import uuid
from pathlib import Path

import gemini as G

ON = os.environ.get("CAPTION_AI") == "bedrock"
REGION = os.environ.get("AWS_REGION") or "ap-northeast-2"
MODEL = "global.anthropic.claude-haiku-5-5"  # 서울에서는 global로만 부를 수 있다. 글과 사진이 서울 밖에서 처리될 수 있다
FOLDER = "captions-tmp/"  # 받아쓸 소리를 잠깐 두는 S3 폴더. 끝나면 지운다
PEOPLE = 10  # 가를 사람 수의 위쪽 끝. Transcribe는 2~30을 받는다
POLL, WAIT = 3, 900  # 받아쓰기가 끝났는지 보는 사이와 기다리는 가장 긴 시간(초)
SETUP = {"AccessDeniedException", "AccessDenied", "UnrecognizedClientException", "ExpiredTokenException", "InvalidAccessKeyId", "NoCredentialsError"}
# 답의 틀. 새 틀마다 처음 한 번 90초까지 걸려서, 질문이 달라도 이 틀 하나만 쓴다
ROW = {"type": "object", "properties": {"question": {"type": "string"}, "option": {"type": "string"}, "percent": {"type": "integer"}}, "required": ["question", "option", "percent"], "additionalProperties": False}
SHAPE = {"type": "object", "properties": {"answers": {"type": "array", "items": ROW}}, "required": ["answers"], "additionalProperties": False}
NEED_EAR = {"voice"}  # 들어야만 답할 수 있는 질문. Claude는 소리를 듣지 못해 묻지 않고 "모름"으로 둔다


def client(name: str):
    import boto3
    from botocore.config import Config

    return boto3.client(name, region_name=REGION, config=Config(connect_timeout=5, read_timeout=120, retries={"mode": "standard", "max_attempts": 4}))


def why(e: Exception) -> str:
    """오류 이름만. 주소나 계정 번호가 들어 있는 글은 넘기지 않는다"""
    return getattr(e, "response", {}).get("Error", {}).get("Code") or type(e).__name__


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

    예: "네"(0.5~0.8초, spk_0), "." → {"text": "네.", "startMs": 500, "endMs": 800, "speaker": "1-spk_0"}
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
            words.append({"text": text, "startMs": round(float(item["start_time"]) * 1000), "endMs": round(float(item["end_time"]) * 1000), "speaker": f"1-{name}"})
    return words


def fetch(url: str) -> dict:
    from urllib.request import urlopen

    with urlopen(url, timeout=60) as reply:  # Transcribe가 준 15분짜리 주소다
        return json.loads(reply.read())


def words(sound: Path) -> list[dict]:
    """소리 전체를 한 번에 받아쓴 단어들. 소리는 S3에 잠깐 올렸다가, 실패해도 지운다"""
    bucket, name = os.environ.get("MEDIA_BUCKET"), f"captions-{uuid.uuid4().hex}"
    if not bucket:
        raise G.Stop("MEDIA_BUCKET이 없습니다.", "server_setup", again=False)
    key, long = f"{FOLDER}{name}.wav", sound.stat().st_size // 2 * 1000 // G.SR
    try:
        s3, ear = client("s3"), client("transcribe")
        with tempfile.TemporaryDirectory(dir=G.DATA) as folder:
            save_wav(sound, Path(folder, "sound.wav"))
            s3.upload_file(str(Path(folder, "sound.wav")), bucket, key)
        try:
            ear.start_transcription_job(
                TranscriptionJobName=name, LanguageCode="ko-KR", MediaFormat="wav", Media={"MediaFileUri": f"s3://{bucket}/{key}"},
                Settings={"ShowSpeakerLabels": True, "MaxSpeakerLabels": PEOPLE},
            )  # fmt: skip
            until = time.monotonic() + WAIT
            while True:
                job = ear.get_transcription_job(TranscriptionJobName=name)["TranscriptionJob"]
                if job["TranscriptionJobStatus"] in ("COMPLETED", "FAILED"):
                    break
                if time.monotonic() > until:
                    raise G.Stop("받아쓰기가 끝나지 않았습니다.", "ai_unavailable", again=True)
                time.sleep(POLL)
            if job["TranscriptionJobStatus"] == "FAILED":
                raise G.Stop("받아쓰기에 실패했습니다.", "ai_unavailable", again=True)
            out = read_words(fetch(job["Transcript"]["TranscriptFileUri"]))
        finally:
            try:
                s3.delete_object(Bucket=bucket, Key=key)
            except Exception as e:  # noqa: BLE001  지우지 못했다고 다 받은 글까지 버리지 않는다
                print("받아쓸 때 올린 소리를 S3에서 지우지 못함:", why(e), flush=True)
        if G.log:
            G.log("amazon-transcribe", {"audio_ms": long}, True)
        try:
            ear.delete_transcription_job(TranscriptionJobName=name)  # 받아쓴 글이 AWS에 90일 남지 않게 한다
        except Exception as e:  # noqa: BLE001  글은 이미 받았다
            print("받아쓴 글을 AWS에서 지우지 못함:", why(e), flush=True)
        return out
    except G.Stop:
        raise
    except Exception as e:  # noqa: BLE001
        raise stop(e) from None


# 글과 사진: Claude
def _claude(content: list[dict], shape: dict) -> tuple[str, dict]:
    body = {
        "anthropic_version": "bedrock-2023-05-31", "max_tokens": 16000, "messages": [{"role": "user", "content": content}],
        "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": shape}},
    }  # fmt: skip
    try:
        reply = json.loads(client("bedrock-runtime").invoke_model(modelId=MODEL, body=json.dumps(body, ensure_ascii=False))["body"].read())
    except Exception as e:  # noqa: BLE001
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
    rows: list[dict] = []
    if asks:
        try:
            text, usage = _claude([*content, {"type": "text", "text": f"{lead}{note}\n\n" + "\n\n".join(lines)}], SHAPE)
            rows = json.loads(text)["answers"]
        except (G.GeminiError, ValueError, KeyError) as e:
            return {"error": str(e) or type(e).__name__, "again": 0}
    got = {(r["question"], r["option"]): min(100, max(0, r["percent"])) / 100 for r in rows}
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
