"""해설을 만들 때 화면에서 살필 곳. 스트리머가 방송 화면에 네모로 그려요.

네모는 [왼쪽, 위, 오른쪽, 아래]이고 화면을 1로 본 비율이에요.
그래서 방송 화면의 크기가 바뀌어도 같은 자리를 가리켜요.
해설 프로그램(experiments/vlm-input/custom.py)과 모양과 규칙이 같아야 해요.
"""

import unicodedata
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

MOST = 12  # 글자 칸은 하나마다 읽는 시간이 들어요
SMALL = 0.004  # 이보다 얇은 칸은 볼 점이 거의 없어요


def tidy(name: str) -> str:
    """이름은 AI에 보내는 글의 [이름 12.0초] 자리에 들어가요. 꼴을 깨는 글자는 빼요."""
    kept = [
        c
        for c in unicodedata.normalize("NFC", name)
        if c not in "[]" and not unicodedata.category(c).startswith("C")
    ]
    name = " ".join("".join(kept).split())[:20].strip()
    if not name:
        raise ValueError("이름이 비었어요")
    return name


def check_box(box: list[float]) -> list[float]:
    left, top, right, bottom = box = [round(x, 4) for x in box]
    if right - left < SMALL or bottom - top < SMALL:
        raise ValueError("칸이 너무 작아요")
    return box


def check_names(places: list) -> list:
    if len({place.name for place in places}) < len(places):
        raise ValueError("이름이 겹쳐요")
    return places


Name = Annotated[str, Field(max_length=100), AfterValidator(tidy)]
Side = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Box = Annotated[
    list[Side], Field(min_length=4, max_length=4), AfterValidator(check_box)
]


class Place(BaseModel):
    name: Name
    box: Box


class Change(Place):
    percent: Annotated[int, Field(ge=1, le=100)]  # 그림이 이만큼 바뀌면 살펴요


class Detection(BaseModel):
    ocr: Annotated[
        list[Place], Field(max_length=MOST), AfterValidator(check_names)
    ] = []  # 글자를 읽을 칸. 비었으면 화면 전체를 읽어요
    pixel: Annotated[
        list[Change], Field(max_length=MOST), AfterValidator(check_names)
    ] = []  # 그림이 바뀌는지 볼 칸
    object: Box | None = None  # 물건을 찾을 곳. 비었으면 화면 전체예요
