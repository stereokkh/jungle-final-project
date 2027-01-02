"""효과음 자막을 빨리 만든다. 느린 모델 하나 대신 빠른 모델에게 세 번 나눠 묻는다.

python quick_sfx.py <영상 또는 .pcm> --plan     보내지 않고 칸과 요청 수만 센다
python quick_sfx.py <영상 또는 .pcm>            모두 보내고 시간을 잰다

1단계: 영상 전체를 짧은 칸으로 나눠, 소리마다 어느 칸에서 났는지 확률을 받는다. 놓치는 것이 없게 후보를 많이 남긴다.
2단계: 후보마다 그 칸만 따로 들려주고 "이 소리가 나는가"를 예/아니오로 묻는다. 맞는 후보와 틀린 후보를 가장 잘 가르는 단계다.
3단계: 남은 후보만 앞뒤를 더 들려주고 어떤 자막이 맞는지, 몇 초에 시작하는지 묻는다.
정하기: 2단계와 3단계의 확률에 얌넷 점수의 절반을 더해 SURE를 넘고, 같은 순간에 더 센 후보가 없으면 자막으로 낸다.

이 모델들은 글을 쓰지 않고 보기마다 확률만 준다. 그래서 자막 글은 아래 NAMES에 적힌 것만 나오고, 모델이 지어낸 글은 나올 수 없다.
기준값 가운데 SURE, UNHEARD, STAY, FLOOR는 여러 영상에서 위아래로 바꿔 보고 확정했다. 나머지는 아직 임시값이다(결과.md의 "확정한 기준값"). 처음 점수는 결과.md의 "세 번 묻기로 효과음 빨리 만들기"에 있다.
"""

import argparse
import base64
import http.client
import io
import json
import os
import random
import re
import ssl
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parent))
import bedrock as A  # noqa: E402
import gemini as G  # noqa: E402
import name_sfx as N  # noqa: E402

HOST, PATH = "google.invalid" if os.environ.get("CAPTION_AI") == "bedrock" else "generativelanguage.googleapis.com", "/v1beta/decisions"  # AWS를 켜면 연결될 수 없는 주소라 구글로 아무것도 가지 않는다
TRUST = ssl.create_default_context()  # 연결마다 인증서 목록을 새로 읽으면 한 단계에 0.15초가 더 든다
WIDE, SHARP = "gemini-decision-1", "gemini-decision-2"  # 무료 한도가 모델마다 따로다. 1단계는 WIDE, 2단계와 3단계는 더 잘 가르는 SHARP가 한다
OUT = G.DATA / "quick"
TOTAL, WAIT = 25, 8  # 전체를 끝낼 시간과 한 번 기다리는 시간(초). 자막 전체가 30초를 넘지 않게 하기 위함이다
SHORT, LONG = 1.5, 4.0  # 1단계 한 칸의 길이(초). 시작 시각은 3단계에서 다시 정한다
PACK, PACK2, PACK3 = 8, 8, 4  # 요청 하나에 넣는 칸 수 (1, 2, 3단계). 2단계를 4로 두면 비슷한 요청이 26개라 자주 거절되고, 자막이 2~4초 늦어진다
SILENT = -60  # 가장 큰 곳도 이보다 작은 칸은 묻지 않는다 (dBFS)
BUDGET = 48000  # 무료 한도는 모델마다 1분에 토큰 50,000개다 (구글이 거절하며 알려 준 값, 2026-12-23)
ROOM = 220  # 2단계로 넘기는 후보 수. 후보 하나에 토큰 약 120개라, 다 채워도 3단계에 LAST개를 물을 토큰이 남는다
LAST, COST = 60, 360  # 3단계로 넘기는 후보 수와 후보 하나의 토큰
FLOOR = 0.13  # 1단계 점수가 이보다 낮으면 자리가 남아도 묻지 않는다. 드라마에서 380째 후보의 점수와 비슷하다
HELP = 0.3  # 1단계 순위를 매길 때 얌넷 점수에 곱해 더하는 값
NEAR = 300  # 2단계에서 칸 앞뒤로 더 들려주는 시간(ms). 넓히면 옆 칸의 소리에도 예라고 한다
SURE = 1.6  # 2단계 확률 + 3단계 확률 + 얌넷 점수의 절반이 이 이상이면 자막으로 낸다
UNHEARD = 0.005  # 얌넷 점수가 이보다 낮으면 구글이 난다고 해도 내지 않는다. 0.01에서 낮추니 사람이 맞다고 한 3곳이 돌아왔고, 새 영상 6편에서는 늘어난 줄이 없었다. 라이브는 재지 않아 0.01(name_sfx.py) 그대로다 (2026-12-28)
CLAP = 1.4  # 박수와 환호만 조금 낮춘다. 사용자가 필요하다고 한 환호 두 곳이 1.42와 1.46이었다 (2026-12-25)
ALONE = 0.9  # 얌넷의 휘파람 점수가 이 이상이면 구글이 망설여도 낸다. 휘파람과 박수가 아닌 종류는 얌넷 혼자 확신한 8번 중 6번이 틀렸다. 진짜로 확인한 휘파람은 옛 영화의 두 번뿐이고, 다른 영상 두 편에서도 이만큼 나왔지만 DENY가 막았다
LOW_ON = False  # 1단계에서 떨어진 웃음과 비명을 따로 되묻기. 연예 한 편에서 4개를 되찾았지만, 섞은 소리에서 새 줄 8개 중 5개가 다른 소리였고 우는 소리를 2번 웃음과 비명으로 적어 끈다 (2026-12-27)
LOW, LOW_ROOM, LOW_YES, WEEPING = 0.06, 60, 0.55, 0.5  # 되물을 가장 낮은 1단계 점수, 가장 많은 수, 3단계로 가는 "예", 같은 칸의 울음 "예"가 이 이상이면 버린다
VOICE_ON = False  # 되살린 웃음과 비명을 견주는 질문으로 거르기(voice). 확인용 새 영상 4편에서 더 찾은 것이 1개와 0개라(3개 이상이어야 함) 불합격, 켜지 않는다 (2026-12-28)
VOICE = {
    "laugh": "laughing", "cry": "crying or sobbing", "scream": "screaming or shrieking", "gasp": "a gasp, sigh or heavy breathing", "sing": "singing",
    "talk": "ordinary talking, even if loud or excited", "none": "none of these, only music, noise or other sounds",
}  # fmt: skip
TELL_ON = False  # 웃음으로 낼 줄을 WIDE에게 견줘 묻고, 울음이 더 크면 울음으로 적기(tell). 우는 소리 7줄에 SHARP는 6줄을 웃음 쪽, WIDE는 6줄을 울음 쪽으로 답했다. 새 드라마 12편에는 웃음으로 잘못 낸 울음이 없어 판정하지 못했고, 꺼 둔다 (2026-12-28) //
WIN = 0.5  # 두 모델 모두에서 그 이름의 확률이 이 이상이어야 낸다. 나머지 이름을 모두 합친 것보다 크다는 뜻이다
LOW_COST, LINES = 280, 6000  # 되묻는 후보 하나의 토큰(함께 묻는 울음까지), 줄 끊기가 같은 1분에 쓸 몫
DENY = 0.25  # 다만 구글이 종, 신호음, 휘파람 종류가 난다고 한 확률이 이보다 낮으면 내지 않는다. 진짜 휘파람은 0.3 이상이었고, 음악이 잦아드는 곳을 휘파람으로 잘못 낸 드라마는 0.07~0.22였다 (2026-12-26)  //
STAY = 0.7  # 이어진 두 칸 모두에서 2단계 확률이 이 이상이면 점수가 모자라도 낸다. 사용자가 들은 새 줄 13개에서 두 칸 이어진 것은 모두 맞았고, 한 칸짜리는 대부분 필요 없었다 (2026-12-25)
TUNE, TALK = 0.5, 0.3  # 얌넷의 음악 점수가 TUNE 이상이고 말 점수가 TALK보다 낮은 창을 음악만 나오는 때로 본다
TUNE_LONG, TUNE_GAP, TUNE_REST = 6, 2, 20  # 음악 창이 이만큼(약 3초) 모이면 낸다. 두 창까지 끊긴 것은 이어진 것으로 본다. 약 10초 멎기 전에는 다시 내지 않는다
TUNE_AGAIN = 246  # 한 번 낸 뒤 창이 이만큼(약 2분) 지나야 다시 낸다. 배경음악이 깔린 방송은 말을 쉴 때마다 나와 30분에 23줄이었다 (2026-12-25)
HEAD, TAIL = 45_000, 50_000  # 음악은 영상의 처음 HEAD와 끝 TAIL(ms) 안에서 시작한 것만 낸다. 들은 음악 12곳에서 고른 값이다. 필요한 시작은 처음 37초까지와 끝 47초부터였고, 48초에 시작한 것은 필요 없었다 (2026-12-25)
TUNE_SHOW = 5000  # 음악 자막이 떠 있는 시간(ms)
FAINT = 0.05  # 얌넷이 이만큼만 들어도 그 순간을 짧게 잘라 다시 묻는다(brief). 말까지 길게 들려주면 구글이 말에 끌려 짧은 소리를 놓친다 (2026-12-25)
BRIEF_SURE = 0.85  # 짧게 물은 확률 + 얌넷 점수의 절반이 이 이상이면 낸다. 섞은 소리 126개에서 12개를 더 찾고 헛줄은 0이었다
BRIEF_ON = False  # 짧게 다시 묻기를 쓸지. 섞은 소리에서는 더 찾았지만, 진짜 영상의 새 줄 7곳은 맞음 1, 필요 없음 4, 틀림 2라 켜지 않는다 (2026-12-25)
BRIEF_MOST, SPARE = 24, 3000  # 짧게 묻는 순간의 가장 많은 수와, 그 몫으로 3단계에서 남겨 두는 토큰
BABY, TIMES = 0.3, 3  # 아기를 고른 확률이 BABY 이상이거나 흐느낌의 TIMES배 이상이어야 "아기 울음소리"로 적는다. 진짜 아기 울음 12개 중 11개가 들고, 어른 울음을 잘못 적은 두 곳(0.11과 0.09, 0.20과 0.08)은 들지 않는다 (2026-12-26)
REFEREE = 0.3  # 호루라기를 고른 확률이 이 이상이어야 호루라기로 적는다. 진짜 호루라기로는 아직 재지 않았다
AROUND = 1000  # 3단계에서 칸 앞뒤로 더 들려주는 시간(ms). 1단계는 소리를 옆 칸에 적기도 한다
CALM, RISE = 0.2, 300  # 구글이 고른 시작 시각의 확률이 CALM보다 낮으면 얌넷이 처음 크게 들은 창에서 RISE(ms) 뒤를 시작으로 본다. 창 하나는 975ms다
LAG = 1000  # 구글이 고른 시작이 얌넷이 처음 크게 들은 때보다 이만큼(ms) 넘게 늦으면 얌넷의 때를 쓴다. 드라마의 비명이 끝난 뒤에 자막이 떴다. 구글의 확률이 여덟 자리에 고르게 퍼져 거의 찍은 것이었다 (2026-12-26)
STEP = 500  # 시작 시각을 고르는 간격(ms)
APART = 600  # 시작이 이보다 가까운 자막은 확률이 높은 하나만 낸다(ms). 한 순간에 여러 줄은 읽을 수 없다
SQUEEZE = threading.Semaphore(4)  # MP3를 한꺼번에 만드는 수. 17개를 같이 만들면 램이 119MB까지 오른다
MP3 = 64000  # 보내는 소리의 크기(1초에 비트 수). 원래는 256,000이다
LEAST = 1000  # 자막 한 줄이 떠 있는 가장 짧은 시간(ms)

# 1단계에서 고르는 이름: (모델에게 보이는 설명, [(3단계에서 고르는 것, 자막 글, 팀 이름표의 묶음)])
NAMES: dict[str, tuple[str, list[tuple[str, str, str]]]] = {
    "scream": ("a scream or shriek", [("a scream", "비명", "scream")]),
    "laugh": ("laughter", [("laughter", "웃음소리", "laugh")]),
    "cry": ("crying or sobbing", [("crying or sobbing", "흐느끼는 소리", "cry"), ("a baby crying", "아기 울음소리", "cry")]),
    # "헉"은 아주 빠르게 들이켤 때만 맞는 말인데 이 모델은 빠르기를 가리지 못한다. 사람이 들은 두 곳 모두 "헉"이 아니었다
    "body": ("a gasp, sigh, cough, groan or heartbeat", [
        ("a sharp gasp", "숨소리", "body"), ("a deep sigh", "한숨", "body"), ("a cough", "기침 소리", "body"), ("a sneeze", "재채기 소리", "body"),
        ("a groan", "신음 소리", "body"), ("a heartbeat", "심장 뛰는 소리", "body"), ("panting", "거친 숨소리", "body"),
    ]),
    "steps": ("footsteps", [("walking", "발소리", "steps"), ("running", "뛰는 발소리", "steps")]),
    "crowd": ("clapping, cheering or a crowd", [("clapping", "박수 소리", "clap"), ("cheering", "환호 소리", "clap"), ("a murmuring crowd", "사람들 웅성거리는 소리", "crowd")]),
    "door": ("a door, lock or drawer", [
        ("a door opening", "문 여는 소리", "door"), ("a door closing", "문 닫히는 소리", "door"), ("a door slamming or bursting open", "문이 쾅 하는 소리", "door"),
        ("a lock or latch", "문 잠그는 소리", "door"), ("a door handle rattling", "문을 덜컹거리는 소리", "door"), ("a drawer", "서랍 여닫는 소리", "door"),
    ]),
    "knock": ("knocking or tapping", [("knocking on a door", "노크 소리", "knock"), ("tapping", "톡톡 두드리는 소리", "knock"), ("keyboard typing", "키보드 치는 소리", "typing")]),
    "bang": ("a boom, thud or impact", [
        ("a dramatic boom sound effect", "쿵 하고 울리는 효과음", "bang"), ("a thud or something falling", "쿵 소리", "bang"), ("an explosion or gunshot", "폭발음", "bang"), ("thunder", "천둥소리", "thunder"),
    ]),
    "break": ("something breaking", [("glass or an object breaking", "깨지는 소리", "break")]),
    "object": ("a click, clink or an object handled", [
        ("a switch or button click", "딸깍 소리", "object"), ("an object put down or dropped", "물건 놓는 소리", "object"), ("a metallic clink", "쨍그랑 부딪치는 소리", "object"),
    ]),
    "rub": ("rustling, scraping or creaking", [("a bag or paper rustling", "부스럭거리는 소리", "rub"), ("clothes rustling", "옷 스치는 소리", "rub"), ("scraping or dragging", "끄는 소리", "rub"), ("creaking", "삐걱거리는 소리", "rub")]),
    "rumble": ("a low ominous hum or drone", [("an ominous hum or riser added for tension", "낮게 깔리는 긴장 효과음", "rumble"), ("a real low rumble", "낮게 울리는 소리", "rumble")]),
    # 드문 소리는 한 질문으로 묶어 토큰을 아낀다. 어느 것인지는 3단계에서 고른다
    "signal": ("a bell, beep, alarm, whistle, phone or ticking", [
        ("a doorbell", "띵동", "bell"), ("a bell, chime or ding", "띵", "bell"), ("a beep", "삐 소리", "alarm"), ("an alarm", "알람 소리", "alarm"), ("a siren", "사이렌 소리", "siren"),
        ("a referee whistle", "호루라기 소리", "whistle"), ("a person whistling", "휘파람 소리", "whistle"), ("a phone ringing or vibrating", "전화 소리", "phone"), ("a ticking clock", "시계 초침 소리", "clock"),
    ]),
    "machine": ("a vehicle, machine or electronic noise", [
        ("a car or motorcycle", "차 소리", "vehicle"), ("a horn", "경적 소리", "horn"), ("a train", "기차 소리", "train"), ("an aircraft", "비행기 소리", "aircraft"), ("a boat", "배 소리", "boat"),
        ("a motor or machine", "기계 소리", "machine"), ("electronic static or glitch", "지지직 소리", "machine"),
    ]),
    "nature": ("wind, water, fire or an animal", [
        ("wind", "바람 소리", "wind"), ("rain", "빗소리", "water"), ("running water or a splash", "물소리", "water"), ("waves", "파도 소리", "water"), ("frying or boiling", "지글지글 끓는 소리", "cook"),
        ("fire crackling", "불타는 소리", "fire"), ("a dog", "개 짖는 소리", "animal"), ("a cat", "고양이 소리", "animal"), ("a bird", "새 소리", "bird"), ("an insect", "벌레 소리", "insect"), ("another animal", "동물 소리", "animal"),
    ]),
}  # fmt: skip
NONE = "none"
DOOR = "문소리"  # 여는지 닫는지 가르지 못한 문. 구글은 문소리 대부분을 0.5도 안 되는 확률로 "닫히는"이라고 답했다. 손잡이를 잡는 소리와 잠긴 문을 흔드는 소리도 그랬다 (2026-12-29)
# 짧게 잘라 다시 묻는 종류: (자막의 묶음, 얌넷에서 볼 묶음들). 휘파람은 얌넷 혼자서도 낸다(whistled). 문소리는 새로 나온 4줄 중 3줄이 장면과 맞지 않아 뺐다 (2026-12-25)
SOB = 3000  # 우는 줄에서 이만큼(ms) 안의 웃음은 같은 우는 장면으로 본다. 얌넷이 울음을 더 크게 들었을 때만 뺀다
BRIEF = {"laugh": ("laugh", "laugh"), "scream": ("scream", "scream"), "cry": ("cry", "cry"), "body": ("body", "body"), "crowd": ("clap", "clap"), "signal": ("siren", "siren")}
SHOW = {"scream", "laugh", "cry", "door", "clap", "whistle", "siren"}  # 이 묶음은 바로 자막으로 낸다. 깨지는 소리(break)도 넣어 봤지만 한 줄도 못 찾고 틀림이 합격선을 넘어 뺐다 (2026-12-25)
DOUBT = {"bang", "bell", "alarm", "phone"}  # 장면에서 난 소리인지 한 번 더 묻는 묶음
ASK = tuple(k for k, (_, names) in NAMES.items() if any(g in SHOW | DOUBT | {"body"} for *_, g in names))  # 자막으로 낼 수 있는 종류만 묻는다. 모두 물으면 발소리 같은 것이 3단계의 자리를 차지해, 들은 문소리를 묻지도 못한다
EAT, MEAL = 0.1, 0.08  # 먹는 소리 점수가 EAT 이상인 창이 MEAL보다 많으면 먹방으로 본다. 먹방 26%, 디저트 만들기 15%, 나머지 20편은 2.3% 이하였다 (2026-12-25)
ADDED = re.compile("효과음|충격음")  # 느린 모델은 편집으로 넣은 소리를 스스로 이렇게 적는다
SLAM = re.compile("쾅|(거칠|거세|세)게.*(열|닫)")  # 문 소리 가운데 중요한 것. 그냥 여닫거나 흔드는 소리는 아니다
REAL = 0.8  # 게임, 스포츠의 편집 소리 48개 중 47개가 이보다 낮았다. 진짜 소리도 많이 빠져서 DOUBT에만 쓴다
FROM = {
    "real": "a real sound made by a person or an object in the scene",
    "added": "a sound effect added in editing, such as a dramatic boom, chime, beep, whoosh or riser",
    NONE: "there is no such sound, only speech, breathing, music or room noise",
}


def cut(loud: list[float]) -> list[tuple[int, int]]:
    """0.05초마다 잰 세기에서 가장 조용한 곳을 골라 SHORT~LONG초로 자른다. 소리가 없는 칸은 뺀다."""
    out, a, low, high = [], 0, int(SHORT * 20), int(LONG * 20)
    while a < len(loud):
        b = min(range(a + low, a + high), key=loud.__getitem__) if len(loud) - a > high else len(loud)
        if max(loud[a:b]) > 32768**2 * 10 ** (SILENT / 10):
            out.append((a * 50, b * 50))
        a = b
    return out


def _clip(sound: Path, a: int, b: int) -> dict:
    """a~b(ms)의 소리를 MP3로. 그대로 보내면 올리는 데 시간이 다 간다 (드라마 한 편에 36MB → 9MB)."""
    import av  # 여는 데 0.1초가 걸려, 보내지 않는 --plan에서는 열지 않는다

    out, end = io.BytesIO(), b * G.SR // 1000
    with SQUEEZE, sound.open("rb") as pcm, av.open(out, "w", format="mp3") as f:
        track = f.add_stream("libmp3lame", rate=G.SR, layout="mono", format="s16p", bit_rate=MP3)
        pcm.seek(a * G.SR // 1000 * 2)
        while part := pcm.read(min(G.SR, end - pcm.tell() // 2) * 2):  # 1초씩 읽어야 램을 덜 쓴다
            frame = av.AudioFrame(format="s16p", layout="mono", samples=len(part) // 2)
            frame.sample_rate = G.SR
            frame.planes[0].update(part.ljust(frame.planes[0].buffer_size, b"\0"))
            f.mux(track.encode(frame))
        f.mux(track.encode(None))
    return {"type": "audio", "data": base64.b64encode(out.getvalue()).decode(), "mime_type": "audio/mp3"}


def first(sound: Path, slots: list[tuple[int, int]]) -> dict:
    """1단계 요청 하나. 이어진 소리를 통째로 들려주고 소리마다 어느 칸에서 났는지 묻는다.

    칸의 시각은 앞에 한 번만 적는다. 보기마다 되풀이하면 토큰이 두 배를 넘어 1분 한도에 걸린다.
    """
    start = slots[0][0]
    times = "\n".join(f"c{n}: {(a - start) / 1000:.1f}-{(b - start) / 1000:.1f} s" for n, (a, b) in enumerate(slots, 1))
    spots = {NONE: ""} | {f"c{n}": "" for n in range(1, len(slots) + 1)}
    return {
        "model": WIDE,
        "input": [{"type": "text", "text": f"A recording from a video, in parts:\n{times}\n{NONE}: not heard\n"}, _clip(sound, start, slots[-1][1])],
        "questions": {k: {"type": "choice", "instructions": f"Which part has {what}?", "criteria": spots} for k, (what, _) in NAMES.items() if k in ASK},
    }  # fmt: skip


def by_slot(packs: list[list[tuple[int, int]]], replies: list[dict]) -> list[dict]:
    """소리마다 받은 답을 칸마다 {이름: 확률}로 뒤집는다. 실패한 요청의 칸은 빈 dict"""
    return [{k: a["probabilities"][f"c{n}"] for k, a in r["reply"]["answers"].items()} if "reply" in r else {} for p, r in zip(packs, replies) for n in range(1, len(p) + 1)]


def pick(slots: list[tuple[int, int]], stage: list[dict], yam: dict, room: int, floor: float = FLOOR) -> list[list[dict]]:
    """1단계 확률에 얌넷 점수를 조금 더해, floor 이상에서 높은 후보 room개를 골라 칸마다 묶는다."""
    every = []
    for (a, b), got in zip(slots, stage):
        for kind, p in got.items():
            p += HELP * max(heard_by(yam, g, a, b) or 0 for g in {g for _, _, g in NAMES[kind][1]})
            if p >= floor:
                every.append({"kind": kind, "p": p, "startMs": a, "endMs": b, "from": max(0, a - AROUND), "to": b + AROUND})
    return by_place(sorted(every, key=lambda w: (-w["p"], w["startMs"], w["kind"]))[:room])


def faint(slots: list[tuple[int, int]], stage: list[dict], yam: dict, wants: list[dict], room: int) -> list[list[dict]]:
    """1단계에서 아깝게 떨어진 웃음과 비명 room개. 우는 소리를 웃음으로 적지 않게, 같은 칸의 울음도 함께 묻는다(지금 후보에 이미 있으면 뺀다)."""
    low = [w for p in pick(slots, stage, yam, 10**6, LOW) for w in p if w["kind"] in ("laugh", "scream") and w["p"] < FLOOR]
    low = sorted(low, key=lambda w: (-w["p"], w["startMs"]))[: max(0, room)]
    asked = {w["startMs"] for w in wants if w["kind"] == "cry"}
    return by_place(low + list({w["startMs"]: w | {"kind": "cry", "p": 0} for w in low if w["startMs"] not in asked}.values()))


def by_place(wants: list[dict]) -> list[list[dict]]:
    """같은 칸의 후보를 묶어 시각 순서로. 소리는 묶음마다 한 번만 보낸다."""
    places: dict[int, list[dict]] = {}
    for w in sorted(wants, key=lambda w: w["startMs"]):
        places.setdefault(w["startMs"], []).append(w)
    return list(places.values())


def second(sound: Path, places: list[list[dict]], near: int = NEAR) -> dict:
    """2단계 요청 하나. 칸마다 따로 들려주고 후보마다 그 소리가 나는지 예/아니오로 묻는다."""
    parts, asks = [{"type": "text", "text": "Short recordings cut from a video. Speech and background music may be present."}], {}
    for n, wants in enumerate(places, 1):
        parts += [{"type": "text", "text": f"\nRecording {n}:"}, _clip(sound, max(0, wants[0]["startMs"] - near), wants[0]["endMs"] + near)]
        for kind in (w["kind"] for w in wants):
            asks[f"{kind}{n}"] = {"type": "noul", "instructions": f"Recording {n} has the sound effect of {NAMES[kind][0]}, not just speech, breathing or music."}
    return {"model": SHARP, "input": parts, "questions": asks}


def third(sound: Path, places: list[list[dict]]) -> dict:
    """3단계 요청 하나. 칸마다 앞뒤를 더 붙여 들려주고, 후보마다 어떤 자막이 맞는지와 언제 시작하는지 묻는다."""
    parts, asks = [{"type": "text", "text": f"Short recordings cut from a video. Answer {NONE} when there is only speech, breathing between words, music or room noise."}], {}
    for n, wants in enumerate(places, 1):
        a, b = wants[0]["from"], wants[0]["to"]
        parts += [{"type": "text", "text": f"\nRecording {n}:"}, _clip(sound, a, b)]
        for kind in (w["kind"] for w in wants):
            what, names = NAMES[kind]
            asks[f"{kind}{n}"] = {
                "type": "choice", "instructions": f"Is {what} really audible in recording {n} as a distinct sound effect? Which one?",
                "criteria": {f"o{i}": text for i, (text, _, _) in enumerate(names)} | {NONE: "not audible"},
            }  # fmt: skip
            asks[f"{kind}{n}t"] = {"type": "choice", "instructions": f"Start of {what} in recording {n}, in seconds?", "criteria": {f"{t / 1000:.1f}": "" for t in range(0, b - a, STEP)}}
    return {"model": SHARP, "input": parts, "questions": asks}


def send(body: dict, key: str, until: float) -> dict:
    """{"reply"} 또는 {"error"}. 끝내 실패하면 그 부분만 자막이 빠진다. again은 거절된 횟수다. 거절돼도 토큰은 쓴 것으로 친다.

    연결이 끊기거나 서버가 붐비면 한 번, 비슷한 요청이 몰렸다고 거절하면 두 번까지 다시 보낸다.
    """
    if A.ON:
        return A.judge(body)
    out, failed, again = {"error": "시간이 다 됨"}, 0, 0
    while failed < 2 and again < 3:
        left = until - time.perf_counter()
        if left < 1:
            break
        size, chunks = G.pieces(body)
        line = http.client.HTTPSConnection(HOST, timeout=min(WAIT, left), context=TRUST)
        try:
            line.request("POST", PATH, chunks(), {"x-goog-api-key": key, "Content-Type": "application/json", "Content-Length": str(size)})
            reply = line.getresponse()
            text = reply.read()
            if reply.status == 200:
                got = json.loads(text)
                G.spent(body["model"], got)
                return {"reply": got, "again": again}
            G.spent(body["model"], None)
            out = {"error": f"HTTP {reply.status}: {' '.join(text[:2000].decode('utf-8', 'replace').replace(key, '(키)').split())[:300]}"}
            if b"query-per-second" in text:  # 1분 한도와 달리 잠깐 쉬면 받아 준다. 거절된 것들이 또 한꺼번에 가지 않게 엇갈려 쉰다
                again += 1
                time.sleep(random.uniform(0.5, 1.5))
                continue
            if reply.status < 500:  # 1분 한도나 잘못된 요청은 바로 다시 보내도 또 거절된다
                break
        except (OSError, ValueError, http.client.HTTPException) as e:
            out = {"error": type(e).__name__}
            G.spent(body["model"], None)
        finally:
            line.close()
        failed += 1
    return out | {"again": again}


NOTING = threading.Lock()


def note(model: str, times: int) -> None:
    """보낸 횟수를 장부에 적는다. 보내기 전에 적으므로 실패한 것도 센다."""
    OUT.mkdir(parents=True, exist_ok=True)
    with NOTING, open(OUT / "sent.txt", "a", encoding="utf-8") as f:  # 따로 되묻기가 동시에 적으면 한 줄이 덮인다
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {model} {times}\n")


def rest() -> float:
    """1분 한도가 비워질 때까지 남은 초. 앞에 보낸 것이 없으면 0"""
    if A.ON:  # 1분마다 비는 무료 한도가 없다
        return 0
    lines = (OUT / "sent.txt").read_text(encoding="utf-8").splitlines() if (OUT / "sent.txt").exists() else []
    # 2026-12-25까지는 연도 없이 적었다. 그 줄에 올해를 붙이면 새해에 지난 12월이 미래가 되어 355일을 기다린다. 모두 지난 일이라 건너뛴다
    last = max((datetime.strptime(line[:19], "%Y-%m-%d %H:%M:%S") for line in lines if line[4:5] == "-"), default=datetime.min)
    return min(70.0, max(0.0, 70 - (datetime.now() - last).total_seconds()))  # 시계가 뒤로 가도 70초를 넘겨 기다리지 않는다


ON_AIR = 120  # 라이브가 이 시간(초) 안에 소식을 남겼으면 켜져 있는 것으로 본다


def air() -> None:
    """라이브가 켜져 있다고 남긴다. 라이브와 VOD는 첫 단계의 모델이 같아 1분 한도를 나눠 쓴다."""
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "on_air").touch()


def on_air() -> bool:
    file = OUT / "on_air"
    return file.exists() and time.time() - file.stat().st_mtime < ON_AIR


def used(replies: list[dict]) -> int:
    return sum(r["reply"]["usage"]["total_input_tokens"] for r in replies if "reply" in r)


def heard_by(yam: dict, group: str, a: int, b: int) -> float | None:
    """얌넷이 그 시각 앞뒤 0.3초까지에서 그 묶음에 준 가장 높은 점수. 판단할 수 없으면 None"""
    hop, win = N.HOP / 16, N.WIN / 16
    return max((x for i, x in enumerate(yam.get(group, [])) if x is not None and i * hop < b + 300 and i * hop + win > a - 300), default=None)


def onset(yam: dict, group: str, a: int, b: int) -> int | None:
    """얌넷이 a~b(ms)에서 그 묶음을 처음 크게 들은 때. 거의 못 들었으면 None. 예: 점수 0, 0.4, 0.6 → 0.4가 나온 창"""
    hop, win = N.HOP / 16, N.WIN / 16
    row = [x or 0 for x in yam.get(group, [])]
    # 바로 앞 창과 평균을 내, 자르는 자리 때문에 한 창에서만 튄 점수를 누른다
    near = [(i * hop, (x + before) / 2) for i, (before, x) in enumerate(zip([0, *row], row)) if a - NEAR <= i * hop + win / 2 < b]
    top = max((x for _, x in near), default=0)
    return round(RISE + next(t for t, x in near if x >= top / 2)) if top >= 0.05 else None


def rises(yam: dict, group: str, at: int) -> bool:
    """at(onset이 준 때)에서 조용하다가 커졌는지. 앞에서부터 이어진 소리면 그때는 시작이 아니다. 예: 점수 0, 0, 0.4 → 그렇다. 0.4, 0.4, 0.4 → 아니다"""
    row, i = [x or 0 for x in yam.get(group, [])], round((at - RISE) * 16 / N.HOP)
    return max(row[max(0, i - 2) : i], default=0) < max(row[i : i + 2], default=0) / 2


@dataclass(frozen=True)
class Rule:
    """영상의 분류마다 켜고 끄는 것. 기본값은 모든 분류에서 쓰는 규칙이다."""

    sounds: bool = True  # 효과음 자막을 낸다
    twice: bool = False  # 이어진 두 칸에서 들은 소리를 점수가 모자라도 낸다(lasting)
    tune: bool = True  # "음악" 자막을 낸다
    middle: bool = False  # 영상 중간의 음악도 낸다
    bang: bool = True  # 쿵 소리와 폭발음을 낸다
    scream_card: bool = True  # 비명에 알림 카드를 띄운다(important)
    sob: float = 0.0  # 소리 모델의 흐느낌 점수가 이만큼은 돼야 "흐느끼는 소리"를 낸다. 0이면 모든 분류에 쓰는 기준이다


# 팀 약속 문서(video-metadata.md)의 category 값. 사용자가 듣고 답한 것이 있는 분류만 다르게 한다 (2026-12-25)
RULES = {
    "요리": Rule(sounds=False),  # 요리와 먹방은 효과음이 없어도 된다
    # 게임의 총소리는 중요하지 않다. 비명은 자막만 내고 알림 카드는 띄우지 않는다
    # 장난으로 우는 시늉과 길게 지르는 말을 흐느낌으로 듣는다. 게임 13편(74분)에서 나온 흐느낌 5줄이 한 편에 몰려 있었고(점수 0.24~0.34) 진짜로 우는 곳은 없었다 (2027-01-02)
    "게임": Rule(twice=True, bang=False, scream_card=False, sob=0.5),
    "예능": Rule(twice=True),
    "연예": Rule(twice=True),
    "연예·일상": Rule(twice=True),  # 수집한 영상은 예능과 연예를 이 이름으로 넣는다
    "음악": Rule(middle=True),  # 노래 영상은 음악이 배경이 아니라 내용이다
    "뉴스": Rule(tune=False),  # 시작 음악은 필요 없다
}


def rule_of(category: str | None) -> Rule:
    """분류를 모르거나 정해 둔 것이 없으면 기본 규칙을 쓴다."""
    return RULES.get(category or "", Rule())


def cards(rows: list[dict], rule: Rule) -> list[dict]:
    """알림 카드를 띄우지 않기로 한 분류면 비명에서 important를 뗀다. 자막 줄은 그대로다."""
    return [{k: x for k, x in r.items() if k != "important"} if r["group"] == "scream" and not rule.scream_card else r for r in rows]


def picked(w: dict) -> tuple[str, str, str]:
    """후보 하나에서 구글이 가장 그럴듯하다고 고른 이름: (3단계에서 고르는 것, 자막 글, 묶음)"""
    names = NAMES[w["kind"]][1]
    i = max(range(len(names)), key=lambda i: w["names"][f"o{i}"])
    best = names[i]
    if best[2] == "door" and w["names"][f"o{i}"] < WIN:
        return best[0], DOOR, "door"
    return best if w["kind"] != "cry" else names[int(is_baby(w["names"]["o0"], w["names"]["o1"]))]


def is_baby(sob: float, baby: float) -> bool:
    """아기 울음인지. 두 확률이 비슷하면 어른의 흐느낌으로 본다. 예: 흐느낌 0.09, 아기 0.11 → 아니다"""
    return baby > sob and (baby >= BABY or baby >= TIMES * sob)


def lasting(places: list[list[dict]]) -> set[int]:
    """같은 소리가 이어진 두 칸 모두에서 뚜렷한 후보들의 id. 예: 웃음이 앞 칸 0.85, 뒤 칸 0.89 → 둘 다. 앞 칸 0.85, 뒤 칸 0.3 → 없음"""
    strong = [w for wants in places for w in wants if "names" in w and w["yes"] >= STAY]
    pairs = [(a, b) for a in strong for b in strong if 0 <= b["startMs"] - a["endMs"] <= 300 and a["kind"] == b["kind"] and picked(a)[2] == picked(b)[2]]
    return {id(w) for pair in pairs for w in pair}


class Tune:
    """창을 차례로 받아, 말 없이 음악만 이어지기 시작한 때를 알려 준다. 올린 영상과 라이브가 같이 쓴다."""

    def __init__(self, again: int = TUNE_AGAIN) -> None:
        self.on, self.off, self.shown, self.since, self.again = 0, 0, False, again, again

    def step(self, window: dict | None) -> bool:
        """이 창에서 음악 자막을 내야 하면 True. 이어지는 음악에 한 번이고, 창 again개(약 2분) 안에는 다시 내지 않는다"""
        self.since += 1
        if window and window.get("music", 0) >= TUNE and window.get("speech", 0) < TALK:
            self.on, self.off = self.on + 1, 0
        else:
            self.off += 1
            self.on = 0 if self.off > TUNE_GAP else self.on
            self.shown = self.shown and self.off <= TUNE_REST
        if self.on < TUNE_LONG or self.shown or self.since < self.again:
            return False
        self.shown, self.since = True, 0
        return True


def tune_row(start: int, end: int) -> dict:
    return {"startMs": start, "endMs": end, "cueType": "bgm", "group": "music", "text": "음악", "kind": "music", "sure": 1.0, "show": True}


def at_edge(ms: float, whole: float | None = None) -> bool:
    """영상의 처음이나 끝인지. 라이브는 언제 끝나는지 몰라 whole 없이 처음만 본다."""
    return ms < HEAD or (whole is not None and ms >= whole - TAIL)


def with_tunes(rows: list[dict], yam: dict, start: int, end: int, middle: bool = True) -> list[dict]:
    """start~end(ms)에서 시작하는 음악 자막을 더한다. 다른 효과음과 겹치면 음악을 줄이거나 뺀다. middle이 False면 영상의 처음과 끝에서만 더한다."""
    # 모든 창을 듣고 음악이 정말 시작한 때로 가린다. 처음과 끝의 창만 들으면, 중간부터 깔리던 음악이 끝 TAIL의 경계에서 새로 시작한 것이 된다
    tune, first, last, out, whole = Tune(0), 0, None, list(rows), len(yam.get("music", [])) * N.HOP / 16
    for i, (music, speech) in enumerate(zip(yam.get("music", []), yam.get("speech", []))):
        before = tune.on
        now = tune.step(None if music is None else {"music": music, "speech": speech})
        first = i if tune.on == 1 and before == 0 else first
        a = round(first * N.HOP / 16)
        if not now or not (middle or at_edge(a, whole)) or (last is not None and i - last < TUNE_AGAIN):
            continue
        last = i
        if not start <= a < end:
            continue
        b = min([a + TUNE_SHOW, *(r["startMs"] for r in rows if r["startMs"] >= a)])
        if b - a >= LEAST and not any(r["startMs"] < a < r["endMs"] for r in rows):
            out.append(tune_row(a, b))
    return sorted(out, key=lambda r: r["startMs"])


def decide(places: list[list[dict]], yam: dict, twice: bool = False, free: bool = False) -> list[dict]:
    """2단계와 3단계의 답과 얌넷 점수로 자막 후보를 정한다. 이어진 칸의 같은 소리는 하나로 잇는다. 종류가 같아도 내지 않는 소리(웅성거림)에 내는 소리(박수)를 이으면 함께 사라지므로 따로 둔다. twice면 lasting도 쓴다. free면 얌넷이 못 들은 웃음과 비명도 버리지 않는다(voice로 다시 거를 때만 켠다)."""
    rows, stay = [], lasting(places) if twice else set()
    for w in (w for wants in places for w in wants if "names" in w):
        _, text, group = picked(w)
        when = {w["from"] + round(float(t) * 1000): p for t, p in w["when"].items()}
        # 더 들려준 앞부분의 소리는 앞 칸의 것이라 되도록 이 칸 안에서 고른다
        when = {t: p for t, p in when.items() if w["startMs"] - STEP <= t < w["endMs"]} or when
        start = max(when, key=when.get)
        heard_at = onset(yam, group, w["startMs"], w["endMs"])
        if heard_at is not None and (when[start] < CALM or (start > heard_at + LAG and rises(yam, group, heard_at))):
            start = heard_at
        end = max(w["endMs"], start + LEAST)
        heard = heard_by(yam, group, start, end)
        sure = w["yes"] + 1 - w["names"][NONE] + (heard or 0) / 2
        if id(w) not in stay and (sure < (CLAP if group == "clap" else SURE) or (heard is not None and heard < UNHEARD and not (free and group in ("laugh", "scream")))):
            continue
        new = {"startMs": start, "endMs": end, "cueType": "sfx", "group": group, "text": text, "kind": w["kind"], "sure": round(sure, 3), "show": True}
        same = next((r for r in rows if r["kind"] == w["kind"] and r["group"] == group and bool(only([r])) == bool(only([new])) and start <= r["endMs"] + 300), None)
        if same:
            same["endMs"] = max(same["endMs"], end)
        else:
            rows.append(new)
    return rows


def late(found: list[dict], low: list[dict], wants: list[dict], yam: dict, twice: bool = False) -> list[dict]:
    """따로 되물은 후보로 정한 줄. 이미 낸 같은 소리나 울음과 겹치면 뺀다. 같은 칸에서 울음도 난다고 했으면 우는 소리를 웃음으로 들은 것이라 뺀다."""
    weep = {w["startMs"]: w.get("yes", 0) for w in [*wants, *low] if w["kind"] == "cry"}
    good = [w for w in low if "names" in w and weep.get(w["startMs"], 0) < WEEPING]
    return [r for r in only(decide(by_place(good), yam, twice)) if not any(f["group"] in (r["group"], "cry") and f["startMs"] < r["endMs"] + 300 and r["startMs"] < f["endMs"] + 300 for f in found)]


def revived(found: list[dict], places: list[list[dict]], low: list[dict], yam: dict, twice: bool = False) -> list[dict]:
    """버려진 웃음과 비명. 얌넷이 못 들어 버린 것과 1단계에서 떨어졌다가 되물은 것이다. 이미 낸 같은 소리나 울음과 겹치면 뺀다. voice로 거르기 전에는 내지 않는다."""
    weep = {w["startMs"]: w.get("yes", 0) for w in [*(w for p in places for w in p), *low] if w["kind"] == "cry"}
    good = by_place([w for w in low if "names" in w and weep.get(w["startMs"], 0) < WEEPING])
    out: list[dict] = []
    for r in only(decide(places, yam, twice, True) + decide(good, yam, twice, True)):
        near = [f for f in found + out if f["startMs"] < r["endMs"] + 300 and r["startMs"] < f["endMs"] + 300]
        if r["group"] in ("laugh", "scream") and not any(f["group"] in (r["group"], "cry") for f in near):
            out.append(r)
    return out


def voice(sound: Path, rows: list[dict], model: str) -> dict:
    """요청 하나. 줄마다 그 소리만 들려주고 웃음, 울음, 비명, 말 가운데 무엇인지 고르게 한다.

    소리마다 "나는가"를 따로 물으면 우는 소리에 웃음도 0.9로 답한다. 한 질문에서 견주면 둘 중 하나만 높아진다.
    """
    parts, asks = [{"type": "text", "text": "Short recordings cut from a video. Background music may be present."}], {}
    for n, r in enumerate(rows, 1):
        parts += [{"type": "text", "text": f"\nRecording {n}:"}, _clip(sound, max(0, r["startMs"] - NEAR), r["endMs"] + NEAR)]
        asks[f"v{n}"] = {"type": "choice", "instructions": f"Which human voice sound best describes recording {n}?", "criteria": VOICE}
    return {"model": model, "input": parts, "questions": asks}


def tell(rows: list[dict], odds: list[dict]) -> list[dict]:
    """웃음 줄마다 견주는 질문의 답(odds)을 보고, 울음이 웃음보다 크면 흐느끼는 소리로 바꾼다. 답이 없으면 그대로 둔다. 예: 웃음 0.08, 울음 0.82 → 흐느끼는 소리"""
    left = iter(odds)
    out = []
    for r in rows:
        o = next(left) if r["group"] == "laugh" else {}
        out.append(only([r | {"group": "cry", "kind": "cry", "text": NAMES["cry"][1][0][1]}])[0] if o.get("cry", 0) > o.get("laugh", 0) else r)
    return out


def moments(yam: dict, spans: list[tuple[int, int]], rows: list[dict]) -> list[list[dict]]:
    """얌넷이 희미하게라도 들은 순간을 창 두 개(약 1.5초)까지 잘라, 순간마다 물을 종류를 묶는다. 이미 낸 줄과 겹치는 순간은 뺀다."""
    hop, win, out = N.HOP / 16, N.WIN / 16, []
    row = {k: [max(x or 0 for x in many) for many in zip(*(yam.get(g, []) for g in groups))] for k, (_, *groups) in BRIEF.items()}
    on = [i for i in range(max(map(len, row.values()), default=0)) if any(i < len(x) and x[i] >= FAINT for x in row.values()) and any(a <= i * hop + win / 2 < b for a, b in spans)]
    runs: list[list[int]] = []
    for i in on:
        if runs and runs[-1] == [i - 1]:
            runs[-1].append(i)
        else:
            runs.append([i])
    for run in runs:
        a, b = round(run[0] * hop), min(round(run[-1] * hop + win), round(spans[-1][1]))
        top = {k: max(x[i] for i in run if i < len(x)) if x else 0 for k, x in row.items()}
        if b - a > win / 2 and not any(r["startMs"] < b and a < r["endMs"] for r in rows):
            out.append([{"kind": k, "startMs": a, "endMs": b, "from": a, "to": b, "heard": x} for k, x in top.items() if x >= FAINT])
    return sorted(sorted(out, key=lambda w: -max(x["heard"] for x in w))[:BRIEF_MOST], key=lambda w: w[0]["startMs"])


def brief(places: list[list[dict]]) -> list[dict]:
    """짧게 잘라 물은 답으로 정한 줄. 한 순간에서 점수가 가장 높은 종류 하나만 낸다. 이름은 얌넷이 들은 묶음의 이름 가운데 고른다."""
    rows = []
    for wants in places:
        w = max((w for w in wants if "yes" in w), key=lambda w: w["yes"] + w["heard"] / 2, default=None)
        if w and "names" in w and w["yes"] + w["heard"] / 2 >= BRIEF_SURE:
            group, start = BRIEF[w["kind"]][0], w["startMs"] + RISE
            _, text = max((w["names"][f"o{i}"], text) for i, (_, text, g) in enumerate(NAMES[w["kind"]][1]) if g == group)
            end = max(w["endMs"], start + LEAST)
            if rows and rows[-1]["group"] == group and start <= rows[-1]["endMs"] + 300:  # 길게 이어진 소리는 한 줄이다
                rows[-1]["endMs"] = end
                continue
            rows.append({"startMs": start, "endMs": end, "cueType": "sfx", "group": group, "text": text, "kind": w["kind"], "sure": round(w["yes"] + w["heard"] / 2, 3), "show": True})
    return rows


def meal(yam: dict) -> bool:
    """먹방인지. 먹방은 효과음 자막을 내지 않고 대사만 낸다(2026-12-25에 사용자가 정함). 너무 조용해서 듣지 않은 창은 빼고 센다."""
    heard = [x for x in yam.get("eat", []) if x is not None]
    return sum(x >= EAT for x in heard) > len(heard) * MEAL


def whistled(yam: dict, spans: list[tuple[float, float]], shift: float = 0) -> list[dict]:
    """얌넷 혼자 확신한 휘파람. spans(ms) 안에서 끝나거나 시작한 창만 본다. yam은 shift(ms)부터 잰 점수다."""
    hop, win, rows = N.HOP / 16, N.WIN / 16, []
    for i, x in enumerate(yam.get("whistle", [])):
        at = shift + i * hop
        if x is None or x < ALONE or not any(a - NEAR <= at + win / 2 < b for a, b in spans):
            continue
        start = round(at + RISE)
        if rows and start <= rows[-1]["endMs"] + 300:
            rows[-1]["endMs"] = start + LEAST
        else:
            rows.append({"startMs": start, "endMs": start + LEAST, "cueType": "sfx", "group": "whistle", "text": "휘파람 소리", "kind": "signal", "sure": 2.0, "show": True})
    return rows


def whistle_name(odds: dict[str, float]) -> str:
    """휘파람인지 호루라기인지. odds는 signal 종류의 이름마다 고를 확률이다. 구글이 호루라기라고 뚜렷하게 고를 때만 그렇게 적는다.

    영화의 휘파람에서 두 확률이 0.12와 0.11처럼 거의 같아, 큰 쪽을 고르면 다섯 번 중 네 번이 호루라기가 됐다 (2026-12-25)
    """
    whistle = max(odds[f"o{i}"] for i, (_, text, _) in enumerate(NAMES["signal"][1]) if text == "호루라기 소리")
    return "호루라기 소리" if whistle >= REFEREE else "휘파람 소리"


def signals(wants: list[dict]) -> list[tuple[float, float, str]]:
    """후보마다 구글이 고른 휘파람의 이름을 settle에 넘길 모양으로 준다. 2단계에서 뚜렷이 아니라고 했으면 빈 글이다."""
    mine = [w for w in wants if w["kind"] == "signal" and "yes" in w]
    return [(w["startMs"], w["endMs"], whistle_name(w["names"]) if w["yes"] >= DENY and "names" in w else "휘파람 소리" if w["yes"] >= DENY else "") for w in mine]


def settle(rows: list[dict], yam: dict, spans: list[tuple[float, float]], shift: float = 0, names: list[tuple[float, float, str]] | None = None) -> list[dict]:
    """자막으로 낼 줄을 마지막으로 정한다. 올린 영상과 라이브가 똑같이 쓴다. rows는 only를 거친 줄이다.
    names는 구글이 (시작, 끝) 사이에서 휘파람과 호루라기 중 고른 이름이다. 없으면 휘파람으로 적는다. 빈 글이면 구글이 뚜렷이 아니라고 한 곳이라 얌넷 혼자 들은 휘파람을 내지 않는다.

    ① 얌넷이 확신한 휘파람을 더하고 ② 우는 장면에 낀 웃음을 빼고 ③ 겹친 웃음과 비명은 "감탄"으로 묶고 ④ 한 순간에는 하나만 남긴다.
    """
    extra = [w for w in whistled(yam, spans, shift) if not any(r["group"] == "whistle" and r["startMs"] < w["endMs"] + 300 and w["startMs"] < r["endMs"] + 300 for r in rows)]
    said = [[t for a, b, t in names or [] if a < w["endMs"] and b > w["startMs"]] for w in extra]
    extra = [w for w, t in zip(extra, said) if not t or any(t)]  # 겹친 칸이 모두 아니라고 해야 뺀다. 칸 경계에 걸린 진짜 휘파람은 앞 칸 0.10, 뒤 칸 0.86이었다
    named = [r | {"text": next((t for a, b, t in names or [] if t and a <= r["startMs"] < b), r["text"])} if r["group"] == "whistle" else r for r in rows + extra]
    return spread(exclaim(weep(named, yam, shift)))


def together(a: dict, b: dict) -> bool:
    """두 줄이 같은 때에 나는지. 짧은 쪽이 8할 넘게 겹쳐야 한다."""
    return min(a["endMs"], b["endMs"]) - max(a["startMs"], b["startMs"]) > 0.8 * min(a["endMs"] - a["startMs"], b["endMs"] - b["startMs"])


def weep(rows: list[dict], yam: dict, shift: float) -> list[dict]:
    """우는 줄에서 SOB초 안에 낀 웃음을 뺀다. 구글은 흐느끼는 소리에 웃음도 0.9로 답해, 우는 장면에 웃음소리가 번갈아 나왔다. 얌넷은 그때마다 울음이 더 높았다 (2026-12-25)

    같은 때의 웃음만 빼면, 흐느낌이 끊긴 사이의 웃음이 남는다. 저장된 답 57벌에서 세 줄이 더 빠졌고, 사람이 맞다고 한 줄은 없었다 (2026-12-26)
    """

    def wrong(laugh: dict, cry: dict) -> bool:
        laughs, cries = (heard_by(yam, g, laugh["startMs"] - shift, laugh["endMs"] - shift) or 0 for g in ("laugh", "cry"))
        return laugh["startMs"] < cry["endMs"] + SOB and cry["startMs"] < laugh["endMs"] + SOB and cries > laughs

    cry = [r for r in rows if r["group"] == "cry"]
    return [r for r in rows if r["group"] != "laugh" or not any(wrong(r, c) for c in cry)]


def exclaim(rows: list[dict]) -> list[dict]:
    """웃음과 비명이 같은 때에 들리면 들뜬 외침이다. 두 줄을 "감탄" 한 줄로 묶는다(2026-12-25에 사용자가 정함).

    짧은 쪽이 8할 넘게 겹칠 때만 묶는다. 게임의 외침은 모두 겹쳤고, 드라마의 진짜 비명과 바로 뒤의 웃음은 많아야 0.55만 겹쳤다.
    """
    rows = list(rows)
    for a in [r for r in rows if r["group"] == "laugh"]:
        for b in [r for r in rows if r["group"] == "scream"]:
            if together(a, b):
                rows = [r for r in rows if r is not a and r is not b]
                a = a | {"startMs": min(a["startMs"], b["startMs"]), "endMs": max(a["endMs"], b["endMs"]), "text": "감탄", "kind": "oh", "sure": max(a["sure"], b["sure"])}
                rows.append(a)
    return rows


def spread(rows: list[dict]) -> list[dict]:
    """한 순간에 여러 줄이면 가장 확실한 하나만 남긴다. 내지 않을 소리를 다 뺀 뒤에 불러야 그 소리가 옆의 자막을 밀어내지 않는다."""
    keep: list[dict] = []
    for r in sorted(rows, key=lambda r: -r["sure"]):
        if all(abs(r["startMs"] - k["startMs"]) > APART for k in keep):
            keep.append(r)
    return sorted(keep, key=lambda r: r["startMs"])


def only(rows: list[dict], doubt: bool = True) -> list[dict]:
    """자막으로 낼 줄(2026-12-24에 사용자가 정함). 사람이 낸 소리와 문, 박수, 휘파람, 사이렌만 낸다. "한숨"은 "숨소리"로 적는다.

    쿵 소리와 알림음(DOUBT)은 영상 편집으로 넣은 것일 때가 많다. really로 확인할 수 있을 때만 doubt를 켠다.
    """
    kept = [r for r in rows if not ADDED.search(r["text"]) and (r["group"] in SHOW or (r["group"] == "body" and "숨" in r["text"]) or (doubt and r["group"] in DOUBT))]
    kept = [r | {"text": "숨소리"} if "한숨" in r["text"] else r for r in kept]
    return [r | {"important": True} if important(r) else r for r in kept]


def important(row: dict) -> bool:
    """놓치면 안 되는 소리인지(2026-12-24에 사용자가 정함): 비명, 울음과 흐느낌, 문이 쾅 하는 소리. 화면은 알림 카드로 한 번 더 보여 주고 음성 해설은 이 소리를 피한다."""
    return row["group"] in {"scream", "cry"} or (row["group"] == "door" and bool(SLAM.search(row["text"])))


def really(sound: Path, rows: list[dict], key: str, until: float) -> tuple[list[dict], list[str]]:
    """쿵 소리와 알림음은 장면에서 난 소리인지 물어, REAL 이상인 줄만 남긴다. 나머지 줄은 묻지 않는다.

    답을 못 받은 줄은 빼고, 그 까닭을 함께 돌려준다. 그래야 편집 소리라서 빠진 것과 가려진다.
    """
    asks = [r for r in rows if r["group"] in DOUBT]
    if not asks:
        return rows, []
    note(SHARP, len(asks))

    def hear(row: dict) -> dict:
        a, b = row["startMs"], row["endMs"]
        start, end = max(0, a - 1500), min(max(b, a + 1500) + 500, a + 6000, sound.stat().st_size // 2 * 1000 // G.SR)
        lead = {"type": "text", "text": "A short recording from a video. Speech and background music may be present."}
        ask = {"type": "choice", "instructions": f"Where does the most distinct non-speech sound at about {(a - start) / 1000:.1f} s come from?", "criteria": FROM}
        return send({"model": SHARP, "input": [lead, _clip(sound, start, end)], "questions": {"from": ask}}, key, until)

    got = G.together(hear, asks)
    fine = {id(r): "reply" in g and g["reply"]["answers"]["from"]["probabilities"]["real"] >= REAL for r, g in zip(asks, got)}
    return [r for r in rows if fine.get(id(r), True)], [g["error"] for g in got if "error" in g]


def make(sound: Path, key: str, slots: list[tuple[int, int]] | None = None, yam: dict | None = None, category: str | None = None) -> dict:
    """소리 → 효과음 자막. 분류(category)마다 RULES의 규칙을 쓴다. 얌넷은 1단계를 묻는 동안 따로 듣는다. 긴 영상은 칸(slots)을 나눠 부르고, 얌넷 점수(yam)는 처음 것을 다시 쓴다."""
    begin, errors, tokens, asked = time.perf_counter(), [], {WIDE: 0, SHARP: 0, "low": 0, "voice": 0, "tell": 0}, 0  # low, voice, tell은 따로 되묻는 몫. 지금 후보의 3단계를 줄이지 않게 따로 센다
    rule, missed = rule_of(category), []
    slots = [] if not rule.sounds else cut(G.loudness(sound)) if slots is None else slots  # 소리를 내지 않는 분류면 아무것도 묻지 않는다

    def ask(model: str, body, jobs: list, bill: str = "") -> list[dict]:
        nonlocal asked
        if not jobs:
            return []
        note(model, len(jobs))
        got = G.together(lambda job: send(body(sound, job), key, begin + TOTAL), jobs)  # 소리를 줄이는 일도 함께 나눠 한다
        (missed if bill else errors).extend(r["error"] for r in got if "error" in r)  # 덤이 실패했다고 errors에 넣으면 vod_captions가 처음부터 다시 만든다
        spent, fine = used(got), sum("reply" in r for r in got)
        tokens[bill or model] += spent + sum(r["again"] for r in got) * spent // max(1, fine)  # 거절된 만큼 3단계에서 덜 묻는다
        asked += len(got)
        return got

    def check(places: list[list[dict]], size: int, body, bill: str = "") -> list[tuple[dict, str, dict]]:
        """(후보, 질문 이름, 답). 실패한 요청의 후보는 빠진다"""
        groups = [places[i : i + size] for i in range(0, len(places), size)]
        replies = ask(SHARP, body, groups, bill)
        return [(w, f"{w['kind']}{n}", r["reply"]["answers"]) for g, r in zip(groups, replies) if "reply" in r for n, wants in enumerate(g, 1) for w in wants]

    packs = [slots[i : i + PACK] for i in range(0, len(slots), PACK)]
    wide, yam = G.together(lambda work: work(), (lambda: ask(WIDE, first, packs), lambda: ({} if not rule.sounds else N.listen(sound)) if yam is None else yam))
    if yam is None:  # 얌넷 없이도 만든다. 점수에서 얌넷 몫이 빠져 자막은 줄어든다
        errors.append("얌넷이 멈춤")
        yam = {}
    times, stage = [time.perf_counter() - begin], by_slot(packs, wide)
    room = 0 if meal(yam) else ROOM  # 먹방이면 더 묻지 않는다
    main = pick(slots, stage, yam, room)
    chosen = [w for p in main for w in p]
    # 지금 후보의 2단계(하나에 약 120)와 3단계, 줄 끊기의 몫을 빼고 남는 만큼만 더 묻는다
    spare = (BUDGET - LINES - len(chosen) * 120 - min(LAST, len(chosen)) * COST) // LOW_COST
    more = faint(slots, stage, yam, chosen, min(LOW_ROOM, spare)) if (LOW_ON or VOICE_ON) and room else []

    def usual() -> tuple[list[dict], list[list[dict]]]:
        wants = []
        for w, q, answers in check(main, PACK2, second):
            w["yes"] = answers[q]["noul"]
            wants.append(w)
        times.append(time.perf_counter() - begin)
        left = max(0, min(LAST, (BUDGET - SPARE * BRIEF_ON - tokens[SHARP]) // COST))
        places = by_place(sorted(wants, key=lambda w: -(w["yes"] + w["p"]))[:left])
        for w, q, answers in check(places, PACK3, third):
            w["names"], w["when"] = answers[q]["probabilities"], answers[q + "t"]["probabilities"]
        return wants, places

    def again() -> list[dict]:
        """떨어진 후보의 2단계와 3단계. 지금 후보와 한 요청에 섞으면 뒤 단계의 답이 약해져 따로, 동시에 묻는다. 덤이라 실패해도 자막은 나온다"""
        back = []
        for w, q, answers in check(more, PACK2, second, "low"):
            w["yes"] = answers[q]["noul"]
            back.append(w)
        weep = {w["startMs"]: w["yes"] for w in back if w["kind"] == "cry"}
        good = [w for w in back if w["kind"] != "cry" and w["yes"] >= LOW_YES and weep.get(w["startMs"], 0) < WEEPING]
        for w, q, answers in check(by_place(good), PACK3, third, "low"):
            w["names"], w["when"] = answers[q]["probabilities"], answers[q + "t"]["probabilities"]
        return back

    (wants, places), low = G.together(lambda work: work(), (usual, again))
    tokens[SHARP] += tokens.pop("low")
    found = [r for r in only(decide(places, yam, rule.twice)) if rule.bang or r["group"] != "bang"]
    unsure = revived(found, places, low, yam, rule.twice) if VOICE_ON else []
    groups = [unsure[i : i + PACK3] for i in range(0, len(unsure), PACK3)]
    both = G.together(lambda model: ask(model, lambda sound, part: voice(sound, part, model), groups, "voice"), (SHARP, WIDE)) if groups else []
    tokens.pop("voice")
    for i, r in enumerate(unsure):  # 한 모델이라도 답하지 않았으면 내지 않는다
        odds = [got[i // PACK3].get("reply", {}).get("answers", {}).get(f"v{i % PACK3 + 1}", {}).get("probabilities", {}) for got in both]
        r["odds"] = [o.get(r["group"], 0) for o in odds]
    found += [{k: x for k, x in r.items() if k != "odds"} for r in unsure if min(r["odds"]) >= WIN]
    if LOW_ON:
        found += late(found, low, wants, yam, rule.twice)
    laughs = [r for r in found if r["group"] == "laugh"] if TELL_ON else []
    if laughs:
        parts = [laughs[i : i + PACK3] for i in range(0, len(laughs), PACK3)]
        replies = ask(WIDE, lambda sound, part: voice(sound, part, WIDE), parts, "tell")
        found = tell(found, [r.get("reply", {}).get("answers", {}).get(f"v{n}", {}).get("probabilities", {}) for part, r in zip(parts, replies) for n in range(1, len(part) + 1)])
    tokens.pop("tell")
    rows, failed = really(sound, found, key, begin + TOTAL)
    # 놓친 소리를 짧게 잘라 다시 묻는다. 덤이라서 실패해도 errors에 넣지 않는다. 넣으면 vod_captions가 처음부터 다시 만든다
    fine, extra = len(errors), moments(yam, slots, rows) if BRIEF_ON and room and slots and tokens[SHARP] < BUDGET - SPARE else []
    for w, q, answers in check(extra, PACK3, lambda sound, places: second(sound, places, 0)):
        w["yes"] = answers[q]["noul"]
    ripe = [[w] for wants in extra for w in wants if "yes" in w and w["yes"] + w["heard"] / 2 >= BRIEF_SURE]
    for w, q, answers in check(ripe, PACK3, third):
        w["names"] = answers[q]["probabilities"]
    del errors[fine:]
    short = [r for r in only(brief(extra)) if r["group"] in SHOW or r["group"] == "body"]
    rows = settle(rows + short, yam, slots, 0, signals(wants))
    rows = cards(rows, rule)
    if meal(yam):
        rows = []  # 얌넷이 혼자 들은 휘파람도 내지 않는다
    elif slots and rule.tune:
        rows = with_tunes(rows, yam, slots[0][0], slots[-1][1], rule.middle)
    errors.extend(failed)
    return {
        "wall": time.perf_counter() - begin, "stages": times, "tokens": tokens, "asked": asked, "errors": errors,
        "slots": slots, "stage": stage, "wants": wants, "places": places, "low": low, "missed": missed, "unsure": unsure, "short": extra, "yam": yam, "rows": rows,
    }  # fmt: skip


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("video", type=Path)
    a.add_argument("--plan", action="store_true")
    o = a.parse_args()
    if o.video.stem not in G.MAY_SEND:
        raise SystemExit("보내도 된다고 정한 영상이 아닙니다.")
    if not o.plan and (left := rest()):
        print(f"1분 한도 때문에 {left:.0f}초 기다림 (잰 시간에 넣지 않음)")
        time.sleep(left)
    start = time.perf_counter()
    with G.sound_file(o.video) as sound:
        if o.plan:
            slots = cut(G.loudness(sound))
            raise SystemExit(f"칸 {len(slots)}개, 1단계 요청 {-(-len(slots) // PACK)}번, 2단계 많아야 {-(-len(slots) // PACK2)}번, 3단계 많아야 {-(-LAST // PACK3)}번")
        got = make(sound, G.read_key())
    got["wall"] = time.perf_counter() - start
    out = OUT / f"{o.video.stem}_{datetime.now():%H%M%S}.json"
    out.write_text(json.dumps({"video": o.video.stem, "model": f"{WIDE}+{SHARP}", "whole": not got["errors"]} | got, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{got['wall']:.1f}초 (1단계 끝 {got['stages'][0]:.1f}, 2단계 끝 {got['stages'][1]:.1f}), 요청 {got['asked']}번, 토큰 {got['tokens']}, 후보 {len(got['wants'])} → {sum(map(len, got['places']))}, 자막 {len(got['rows'])}개 -> {out}")
    for e in dict.fromkeys(got["errors"]):
        print("  실패", got["errors"].count(e), e)
