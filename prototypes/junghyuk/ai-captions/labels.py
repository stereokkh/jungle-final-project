"""YAMNet 라벨 521개를 자막 글로 바꾸는 표와 기준값.

라벨은 번호나 이름 전체로만 찾는다. 글자 일부로 찾으면 Train이 rain에 걸려 빗소리가 된다.
"""

DIALOGUE = {*range(0, 11), 12}  # 비명(11)은 말이 아니라 놓치면 안 되는 소리라서 뺐다
BGM = {*range(24, 33), *range(132, 195), *range(203, 277)}  # 종소리(195~202)는 음악이 아니라 효과음으로 본다
# 무음, 공간 울림, 잡음, 방송처럼 자막으로 써도 뜻이 없는 라벨
IGNORED = {456, 457, 458, 491, 492, *range(494, 516), 518, 519, 520}

# 묶음: (넓은 이름, 라벨 번호). 확실하지 않으면 넓은 이름만 보여 준다.
GROUPS: dict[str, tuple[str, set[int]]] = {
    "scream": ("비명 같은 소리", {11}),
    "laugh": ("웃음소리", {*range(13, 19)}),
    "cry": ("우는 소리", {*range(19, 23)}),
    "body": ("사람이 내는 소리", {23, 33, 34, *range(36, 46), 49, 50, 51, 52, 53, 54, 55, 59, 60}),
    "steps": ("발소리", {46, 47, 48, 120}),
    "clap": ("박수·환호 소리", {56, 57, 58, 61, 62}),
    "crowd": ("여러 사람 소리", {63, 64, 65, 66}),
    "animal": ("동물 소리", {*range(67, 87), *range(88, 106), 117, 118, 119, *range(127, 132)}),
    "bird": ("새 소리", {*range(106, 117)}),
    "insect": ("벌레 소리", {*range(121, 127)}),
    "bell": ("종 같은 소리", {87, *range(195, 203), 349, 350, 476, 477, 489}),
    "wind": ("바람 소리", {277, 278, 279}),
    "thunder": ("천둥 같은 소리", {280, 281}),
    "water": ("물소리", {*range(282, 290), 291, 364, 365, 366, 368, *range(438, 450), 488}),
    "cook": ("끓거나 지글거리는 소리", {290, 361, 450, 484}),
    "fire": ("불타는 소리", {292, 293}),
    "boat": ("배 소리", {*range(295, 300)}),
    "vehicle": ("탈것 소리", {294, 300, 301, *range(305, 312), 314, 315, 320, 321, 335, 336}),
    "horn": ("경적 같은 소리", {302, 303, 312, 325, 395}),
    "whistle": ("휘파람·호루라기 같은 소리", {35, 324, 396, 397}),
    "alarm": ("알람 같은 소리", {304, 313, 382, 389, 392, 393, 394, 451, 475}),
    "siren": ("사이렌 같은 소리", {316, 317, 318, 319, 390, 391}),
    "train": ("기차 소리", {322, 323, 326, 327, 328}),
    "aircraft": ("비행기·헬기 소리", {*range(329, 335)}),
    "machine": (
        "기계 소리",
        {*range(337, 348), 362, 363, 367, 369, 370, 371, 376, 398, 399, *range(403, 408), 409, 412, *range(414, 420), 482},
    ),
    "door": ("문·서랍 소리", {348, 351, 352, 356, 357}),
    "knock": ("두드리는 소리", {353, 354, 413, 454, 455, 459, 461, 462}),
    "typing": ("자판 소리", {378, 379, 380}),
    "phone": ("전화 소리", {*range(383, 389)}),
    "clock": ("시계 소리", {400, 401, 402}),
    "bang": ("쾅 하는 소리", {*range(420, 431), 460}),
    "break": ("깨지거나 부서지는 소리", {*range(431, 438), 463, 464, 472}),
    "object": ("물건이 부딪치는 소리", {358, 359, 360, 372, 373, 374, 375, 377, 381, 408, 410, 411, 465, 478, 483, 485, 486}),
    "rub": ("긁히거나 스치는 소리", {355, 452, 453, *range(466, 472), 473, 474, 479, 480, 481, 493}),
    "rumble": ("낮게 울리는 소리", {487, 490, 516, 517}),
}
GROUP_OF = {i: g for g, (_, ids) in GROUPS.items() for i in ids}

# 확실할 때만 쓰는 이름. 여기 없으면 묶음의 넓은 이름을 쓴다.
SPECIFIC: dict[str, str] = {
    "Screaming": "비명", "Baby laughter": "아기 웃음소리", "Giggle": "키득거리는 웃음",
    "Baby cry, infant cry": "아기 울음소리", "Crying, sobbing": "흐느끼는 소리", "Sigh": "한숨",
    "Groan": "신음 소리", "Snoring": "코 고는 소리", "Gasp": "숨을 헉 들이켬", "Cough": "기침 소리",
    "Sneeze": "재채기 소리", "Heart sounds, heartbeat": "심장 뛰는 소리", "Stomach rumble": "배에서 꼬르륵 소리",
    "Chewing, mastication": "씹는 소리", "Run": "뛰는 발소리", "Clapping": "박수 소리", "Applause": "박수갈채",
    "Cheering": "환호 소리", "Children playing": "아이들 노는 소리", "Dog": "개 소리", "Bark": "개 짖는 소리",
    "Growling": "으르렁거리는 소리", "Cat": "고양이 소리", "Meow": "고양이 울음소리", "Horse": "말 소리",
    "Clip-clop": "말발굽 소리", "Moo": "소 울음소리", "Pig": "돼지 소리", "Sheep": "양 소리",
    "Chicken, rooster": "닭 소리", "Crowing, cock-a-doodle-doo": "닭 우는 소리", "Duck": "오리 소리",
    "Crow": "까마귀 소리", "Owl": "부엉이 소리", "Cricket": "귀뚜라미 소리", "Mosquito": "모기 소리",
    "Bee, wasp, etc.": "벌 소리", "Frog": "개구리 소리", "Doorbell": "초인종 소리", "Ding-dong": "딩동 소리",
    "Church bell": "교회 종소리", "Bicycle bell": "자전거 벨 소리", "Wind chime": "풍경 소리",
    "Rustling leaves": "나뭇잎 스치는 소리", "Thunder": "천둥소리", "Thunderstorm": "천둥 치는 폭풍우 소리",
    "Rain": "빗소리", "Rain on surface": "빗소리", "Raindrop": "빗방울 소리", "Stream": "시냇물 소리",
    "Waterfall": "폭포 소리", "Ocean": "파도 소리", "Waves, surf": "파도 소리", "Water tap, faucet": "수돗물 소리",
    "Toilet flush": "변기 물 내리는 소리", "Splash, splatter": "첨벙 소리", "Drip": "물방울 소리",
    "Pour": "물 따르는 소리", "Frying (food)": "지글지글 굽는 소리", "Boiling": "물 끓는 소리",
    "Fire": "불타는 소리", "Crackle": "타닥타닥 타는 소리", "Vehicle horn, car horn, honking": "자동차 경적 소리",
    "Air horn, truck horn": "트럭 경적 소리", "Train horn": "기차 경적 소리", "Tire squeal": "타이어 끌리는 소리",
    "Skidding": "미끄러지는 타이어 소리", "Motorcycle": "오토바이 소리", "Car passing by": "차 지나가는 소리",
    "Car alarm": "자동차 경보음", "Reversing beeps": "후진 경고음", "Alarm clock": "알람 시계 소리",
    "Smoke detector, smoke alarm": "연기 경보음", "Fire alarm": "화재 경보음", "Buzzer": "버저 소리",
    "Beep, bleep": "삐 소리", "Siren": "사이렌 소리", "Police car (siren)": "경찰차 사이렌",
    "Ambulance (siren)": "구급차 사이렌", "Fire engine, fire truck (siren)": "소방차 사이렌",
    "Train whistle": "기차 기적 소리", "Whistling": "휘파람 소리", "Whistle": "호루라기 소리",
    "Subway, metro, underground": "지하철 소리", "Helicopter": "헬리콥터 소리",
    "Fixed-wing aircraft, airplane": "비행기 소리", "Engine starting": "시동 거는 소리",
    "Accelerating, revving, vroom": "엔진 부릉 소리", "Chainsaw": "전기톱 소리", "Vacuum cleaner": "청소기 소리",
    "Hair dryer": "드라이어 소리", "Drill": "드릴 소리", "Jackhammer": "착암기 소리", "Sewing machine": "재봉틀 소리",
    "Slam": "문이 쾅 닫히는 소리", "Sliding door": "미닫이문 소리", "Knock": "똑똑 노크 소리", "Hammer": "망치 소리",
    "Slap, smack": "찰싹 소리", "Basketball bounce": "공 튀는 소리", "Computer keyboard": "키보드 소리",
    "Typewriter": "타자기 소리", "Telephone bell ringing": "전화벨 소리", "Ringtone": "휴대폰 벨 소리",
    "Busy signal": "통화 중 신호음", "Tick-tock": "시계 째깍 소리", "Explosion": "폭발 소리",
    "Gunshot, gunfire": "총소리", "Machine gun": "기관총 소리", "Fireworks": "폭죽 소리", "Firecracker": "폭죽 소리",
    "Shatter": "유리 깨지는 소리", "Smash, crash": "와장창 부서지는 소리", "Keys jangling": "열쇠 짤랑 소리",
    "Coin (dropping)": "동전 떨어지는 소리", "Camera": "카메라 셔터 소리", "Whoosh, swoosh, swish": "휙 지나가는 소리",
    "Creak": "삐걱 소리", "Tearing": "찢는 소리",
}  # fmt: skip

# 놓치면 안 되는 소리(important)와 급한 소리(urgent). 팀이 아직 정하지 않은 기준의 제안값이다.
IMPORTANT_GROUPS = {"scream", "alarm", "siren", "phone", "horn"}
IMPORTANT_LABELS = {"Doorbell", "Ding-dong", "Knock", "Baby cry, infant cry", "Explosion", "Gunshot, gunfire", "Machine gun", "Shatter"}
URGENT_LABELS = {
    "Screaming", "Explosion", "Gunshot, gunfire", "Machine gun", "Fire alarm", "Smoke detector, smoke alarm",
    "Siren", "Vehicle horn, car horn, honking",
}  # fmt: skip

BGM_TEXT = {
    "Singing": "노래", "Choir": "합창", "Opera": "성악", "Rapping": "랩", "Humming": "흥얼거리는 노래",
    "Piano": "피아노 음악", "Guitar": "기타 음악", "Violin, fiddle": "바이올린 음악", "Drum": "북 치는 음악",
}  # fmt: skip

# 기준값 (넓은 이름을 쓰는 값, 자세한 이름을 쓰는 값). 시제품의 0.12와 0.25를 그대로 옮겼다.
# 소리마다 다른 값은 라벨이 붙은 자료로 잰 뒤 OVERRIDES에만 넣는다. 없으면 DEFAULT를 쓴다.
DEFAULT = (0.12, 0.25)
OVERRIDES: dict[str, tuple[float, float]] = {}


def is_important(group: str, label: str) -> bool:
    return group in IMPORTANT_GROUPS or label in IMPORTANT_LABELS


def threshold(key: str) -> tuple[float, float]:
    return OVERRIDES.get(key, DEFAULT)
