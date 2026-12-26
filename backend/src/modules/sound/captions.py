from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

Ms = Annotated[int, Field(ge=0, strict=True)]
Ratio = Annotated[float, Field(ge=0, le=1)]


class Span(BaseModel):
    startMs: Ms
    endMs: Ms

    @model_validator(mode="after")
    def check_order(self):
        if self.startMs >= self.endMs:
            raise ValueError("startMs는 endMs보다 앞이어야 해요")
        return self


class Fly(BaseModel):
    """소리가 난 물건에서 튀어나올 글자. x와 y는 영상 화면 전체를 1로 본 자리예요."""

    text: str
    x: Ratio
    y: Ratio


class Word(Span):
    text: str
    fontKey: str | None = None
    # effect와 fly는 효과음에서 움직일 단어 하나에만 있어요.
    effect: (
        Literal["slam", "hit", "ring", "shatter", "scream", "far", "fear", "sad"] | None
    ) = None
    fly: Fly | None = None


class Cue(Span):
    id: int
    version: int = 1
    layer: int
    cueType: Literal["dialogue", "sfx", "bgm"]
    speaker: str | None
    text: Annotated[str, Field(min_length=1)]
    style: str
    important: bool | None = None
    urgent: bool | None = None
    styleOverride: dict | None = None
    motionPreset: str | None = None
    motion: dict | None = None
    words: list[Word] | None = None

    @model_validator(mode="after")
    def check_words(self):
        for word in self.words or []:
            if word.startMs < self.startMs or word.endMs > self.endMs:
                raise ValueError(f"단어의 시각이 줄 밖이에요: {word.text}")
        return self


class Captions(BaseModel):
    """DB에 그대로 담는 부분. 필드는 docs/interfaces/sound-caption.md(I3)예요."""

    credit: str
    usedFonts: Annotated[list[str], Field(max_length=5)]
    styles: dict[str, dict]
    cues: list[Cue]


BRACKETS = {"sfx": "[", "bgm": "[♬ "}


def to_body(track: dict) -> dict:
    """자막 프로그램의 결과를 I3에 맞춰요. 모양이 틀리면 ValidationError로 멈춰요."""
    cues = []
    ordered = sorted(track["cues"], key=lambda c: c["startMs"])
    for number, cue in enumerate(ordered, 1):
        kind = cue["cueType"]
        text = cue["text"]
        if kind in BRACKETS and not text.startswith("["):
            text = f"{BRACKETS[kind]}{text}]"
        same = {"speaker": None, "style": "default", "layer": int(kind == "bgm")}
        cues.append(same | cue | {"id": number, "text": text})
    font = {"fontKey": "pretendard", "fontScale": 0.045}
    body = {
        "credit": track.get("credit", "AI가 만든 자막 (검수 전)"),
        "usedFonts": track.get("usedFonts", ["pretendard"]),
        "styles": track.get("styles", {"default": font}),
        "cues": cues,
    }
    kept = Captions.model_validate(body).model_dump(exclude_none=True)
    for cue in kept["cues"]:
        cue.setdefault("speaker", None)  # 모르는 화자는 null로 꼭 보내요
    return kept


def stamp(ms: int) -> str:
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    return f"{minutes // 60:02}:{minutes % 60:02}:{seconds:02}.{ms:03}"


def to_vtt(cues: list[dict]) -> str:
    """WebVTT로 바꿔요. 글에 <나 빈 줄이 있어도 다음 줄이 깨지지 않게 해요."""
    out = ["WEBVTT\n"]
    for cue in cues:
        text = f"({cue['speaker']}) {cue['text']}" if cue["speaker"] else cue["text"]
        text = " ".join(text.split())
        for mark, safe in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;")):
            text = text.replace(mark, safe)
        time = f"{stamp(cue['startMs'])} --> {stamp(cue['endMs'])}"
        out.append(f"{cue['id']}\n{time}\n{text}\n")
    return "\n".join(out)
