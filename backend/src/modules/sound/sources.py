"""자막을 만들어도 되는 영상. 줄 세우기, 맡기, 순번, 화면의 버튼이 모두 이 조건을 써요.

자막을 만들면 소리와 화면이 바깥 AI(AWS)로 가요. 그래서 우리가 수집한 영상만 맡아요.
"""

# 다시보기 자막 켜는 법: False를 True로 바꾸고 배포해요.
# 켜면 방송의 소리와 화면이 AWS의 AI로 가고 돈이 드니, 팀이 정한 뒤에 켜요.
# 직접 올린 영상은 켜도 빠져요.
REPLAYS = False
# 긴 방송 하나가 뒤의 영상을 몇 시간씩 막지 않게 해요.
LONGEST_MS = 60 * 60 * 1000


def allowed(replays: bool) -> str:
    """videos v에 거는 SQL 조건"""
    if not replays:
        return "(v.origin = 'collected')"
    # 다시보기의 video_id는 방송 번호로 만들어요(live/replay.py).
    return f"""(v.origin = 'collected' OR v.duration_ms <= {LONGEST_MS} AND EXISTS (
        SELECT 1 FROM lives l
        WHERE l.live_id IN ('l' || substr(v.video_id, 2), substr(v.video_id, 2))))"""


ALLOWED = allowed(REPLAYS)
