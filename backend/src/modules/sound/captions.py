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


class Spot(BaseModel):
    x: Ratio
    y: Ratio


class Fly(Spot):
    """소리가 난 물건에서 튀어나올 글자. x와 y는 영상 화면 전체를 1로 본 자리예요."""

    text: str
    to: Spot | None = None  # 떨어지는 글자가 닿을 자리
    # 물건이 움직이는 길 [ms, x, y]. ms는 글자가 튀어나온 때(startMs)부터 세요.
    path: Annotated[list[tuple[Ms, Ratio, Ratio]], Field(min_length=1)] | None = None
    startMs: Ms | None = None
    lastMs: Ms | None = None  # 장면이 바뀌어 글자가 사라져야 하는 때


class Word(Span):
    text: str
    fontKey: str | None = None
    # effect와 fly는 효과음에서 움직일 단어 하나에만 있어요.
    effect: (
        Literal[
            *("slam", "hit", "ring", "shatter", "scream", "far", "fear", "sad"),
            *("laugh", "clap", "cheer", "whistle", "breath"),
        ]
        | None
    ) = None
    fly: Fly | None = None


class Music(BaseModel):
    """음악이 흐르는 동안 보여 줄 막대. stepMs마다 숫자 다섯 개(낮은 소리부터)예요."""

    endMs: Ms  # 음악이 꺼지는 때. 줄이 먼저 끝날 수 있어요
    stepMs: Annotated[int, Field(gt=0, strict=True)]
    bars: Annotated[str, Field(pattern=r"^([0-9]{5})*$")]
    corner: Literal["lt", "rt", "lb", "rb"]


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
    turn: bool | None = None  # 앞줄과 다른 사람이 말해요. 화면이 앞에 "- "를 붙여요
    song: bool | None = None  # 노래 가사예요
    original: str | None = None  # 번역하기 전의 말
    language: str | None = None  # original의 언어. 예: 영어
    music: Music | None = None
    # 박자를 맞춰 친 박수의 때(영상 시작부터 ms). 화면이 그때마다 글씨를 키워요
    beats: list[Ms] | None = None
    unsure: bool | None = None  # AI가 약하게 들은 소리예요. 검수 화면에만 보여요

    @model_validator(mode="after")
    def check_words(self):
        if self.music and self.music.endMs <= self.startMs:
            raise ValueError("음악이 줄보다 먼저 끝나요")
        if any(not self.startMs <= beat < self.endMs for beat in self.beats or []):
            raise ValueError("박자의 시각이 줄 밖이에요")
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
