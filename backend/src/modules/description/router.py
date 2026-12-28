from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel

from src.errors import ApiError

router = APIRouter(tags=["description"])


class Cue(BaseModel):
    """해설 한 줄. 시각은 영상의 처음을 0으로 한 ms예요."""

    start_ms: int
    end_ms: int  # 음성이 실제로 끝나는 시각. 플레이어가 이때 영상 소리를 되돌려요
    text: str
    audio_url: str


class Track(BaseModel):
    """영상 1개의 해설. 필드는 docs/interfaces/description-track.md(I2)를 따라요."""

    video_id: str
    version: int
    created_at: datetime
    cues: list[Cue]


# shortcut: 화면이 먼저 연결해 볼 수 있게 I2의 예시를 그대로 돌려줘요.
# 음성 주소는 지어낸 값이라 소리가 나지 않아요. 해설을 DB에 저장하면 지워요.
SAMPLE = Track(
    video_id="v_8f3k2m",
    version=1,
    created_at="2026-12-24T05:10:20Z",
    cues=[
        Cue(
            start_ms=5700,
            end_ms=7200,
            text="냄비에서 김이 오른다.",
            audio_url="https://cdn.example.com/hls/v_8f3k2m/description/1/1.m4a",
        ),
        Cue(
            start_ms=14000,
            end_ms=15900,
            text="불을 줄이고 뚜껑을 덮는다.",
            audio_url="https://cdn.example.com/hls/v_8f3k2m/description/1/2.m4a",
        ),
    ],
)


@router.get("/videos/{video_id}/description")
def get_description(video_id: str) -> Track:
    if video_id != SAMPLE.video_id:
        raise ApiError(404, "description_not_found", "아직 해설이 없는 영상입니다.")
    return SAMPLE
