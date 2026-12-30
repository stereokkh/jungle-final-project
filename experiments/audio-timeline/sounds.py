"""YAMNet 점수로 '언제 어떤 소리가 났나'를 구한다. 같은 순간의 여러 소리를 모두 남긴다."""

import csv

import numpy as np

SR = 16000
WIN = 15600  # YAMNet 입력 길이 0.975초
HOP = 3900  # 0.244초마다 한 번

START = 0.30  # 이 점수를 넘으면 소리가 시작된 것으로 본다
KEEP = 0.15  # 시작한 뒤에는 이 점수까지 이어진 것으로 본다
SPECIFIC = 0.30  # 자세한 이름은 이 점수를 넘을 때만 쓴다
MIN_STEPS = 2  # 창이 0.975초라 진짜 소리는 여러 칸에서 START를 넘는다. 한 칸만 넘으면 버린다
BRIDGE = 1.0  # 같은 종류가 이 초 안에 다시 나면 이어진 것으로 본다
QUIET_RMS = 0.002

# (넓은 이름, 넓은 이름의 라벨들, {자세한 이름: 라벨들}). 라벨은 YAMNet의 영어 이름이다.
# 사람 말은 받아쓰기가 맡으므로 여기 없다.
GROUPS = [
    ("음악", ["Music", "Musical instrument"], {"노래": ["Singing", "Song", "Vocal music", "Choir"]}),
    ("사람 소리", [], {
        "웃음소리": ["Laughter", "Baby laughter", "Giggle", "Snicker", "Belly laugh", "Chuckle, chortle"],
        "울음소리": ["Crying, sobbing", "Baby cry, infant cry", "Whimper", "Wail, moan"],
        "비명": ["Screaming"],
        "한숨": ["Sigh"],
        "숨소리": ["Breathing", "Wheeze", "Gasp", "Pant"],
        "코 고는 소리": ["Snoring"],
        "기침": ["Cough", "Throat clearing"],
        "재채기": ["Sneeze"],
        "씹는 소리": ["Chewing, mastication", "Biting"],
    }),
    ("발소리", ["Walk, footsteps", "Run", "Shuffle"], {}),
    ("사람들 소리", ["Chatter", "Crowd", "Hubbub, speech noise, speech babble"], {
        "박수": ["Applause", "Clapping"], "환호": ["Cheering"],
    }),
    ("동물 소리", ["Animal", "Domestic animals, pets", "Wild animals", "Livestock, farm animals, working animals"], {
        "새소리": ["Bird", "Bird vocalization, bird call, bird song", "Chirp, tweet", "Squawk", "Pigeon, dove",
                 "Coo", "Crow", "Caw", "Owl", "Hoot"],
        "날갯짓": ["Bird flight, flapping wings"],
        "개 소리": ["Dog", "Bark", "Yip", "Howl", "Bow-wow", "Growling", "Whimper (dog)"],
        "고양이 소리": ["Cat", "Purr", "Meow", "Caterwaul"],
        "말 소리(동물)": ["Horse", "Clip-clop", "Neigh, whinny"],
        "소 울음": ["Cattle, bovinae", "Moo"],
        "닭 소리": ["Chicken, rooster", "Cluck", "Crowing, cock-a-doodle-doo"],
        "벌레 소리": ["Insect", "Cricket", "Mosquito", "Fly, housefly", "Buzz", "Bee, wasp, etc."],
        "개구리 소리": ["Frog", "Croak"],
    }),
    ("바람 소리", ["Wind", "Wind noise (microphone)"], {"나뭇잎 소리": ["Rustling leaves"]}),
    ("천둥", ["Thunderstorm", "Thunder"], {}),
    ("물소리", ["Water", "Liquid", "Splash, splatter", "Pour", "Drip", "Trickle, dribble", "Gush", "Stream",
             "Water tap, faucet", "Sink (filling or washing)", "Fill (with liquid)"], {
        "빗소리": ["Rain", "Raindrop", "Rain on surface"],
        "파도 소리": ["Ocean", "Waves, surf"],
        "물 끓는 소리": ["Boiling"],
    }),
    ("불 타는 소리", ["Fire"], {}),
    ("차량 소리", ["Vehicle", "Motor vehicle (road)", "Car", "Car passing by", "Truck", "Bus",
              "Traffic noise, roadway noise"], {
        "경적": ["Vehicle horn, car horn, honking", "Toot", "Air horn, truck horn"],
        "타이어 미끄러지는 소리": ["Skidding", "Tire squeal"],
        "오토바이": ["Motorcycle"],
        "기차 소리": ["Rail transport", "Train", "Train whistle", "Train horn", "Railroad car, train wagon"],
        "비행기 소리": ["Aircraft", "Aircraft engine", "Jet engine", "Fixed-wing aircraft, airplane"],
        "헬리콥터": ["Helicopter"],
    }),
    ("경보음", ["Alarm"], {
        "사이렌": ["Siren", "Civil defense siren", "Emergency vehicle", "Police car (siren)", "Ambulance (siren)",
                "Fire engine, fire truck (siren)"],
        "전화벨": ["Telephone", "Telephone bell ringing", "Ringtone"],
        "알람 시계": ["Alarm clock"],
        "초인종": ["Doorbell", "Ding-dong"],
    }),
    ("문소리", ["Door", "Sliding door"], {"문 닫히는 소리": ["Slam"], "노크": ["Knock"]}),
    ("부엌 소리", ["Dishes, pots, and pans", "Cutlery, silverware", "Cupboard open or close",
              "Drawer open or close"], {
        "칼질 소리": ["Chopping (food)"],
        "지글거리는 소리": ["Frying (food)", "Sizzle"],
    }),
    ("기계 소리", ["Mechanisms", "Engine", "Light engine (high frequency)", "Medium engine (mid frequency)",
              "Heavy engine (low frequency)", "Tools", "Power tool", "Drill", "Jackhammer", "Sewing machine",
              "Mechanical fan", "Air conditioning", "Vacuum cleaner", "Blender", "Hair dryer"], {
        "키보드 소리": ["Typing", "Computer keyboard", "Typewriter"],
        "시계 소리": ["Clock", "Tick", "Tick-tock"],
        "카메라 셔터": ["Camera", "Single-lens reflex camera"],
    }),
    ("폭발음", ["Explosion", "Boom", "Eruption"], {
        "총소리": ["Gunshot, gunfire", "Machine gun", "Fusillade", "Artillery fire", "Cap gun"],
        "불꽃놀이": ["Fireworks", "Firecracker"],
    }),
    ("부딪히는 소리", ["Thump, thud", "Thunk", "Bang", "Slap, smack", "Whack, thwack", "Smash, crash", "Breaking",
                "Clang", "Clatter"], {"유리 소리": ["Glass", "Chink, clink", "Shatter"]}),
    ("휙 하는 소리", ["Whoosh, swoosh, swish"], {}),
    ("바스락거리는 소리", ["Rustle", "Crumpling, crinkling", "Tearing"], {}),
    ("삐 소리", ["Beep, bleep"], {}),
]


def load_names(csv_path):
    with open(csv_path, encoding="utf-8") as f:
        return [row["display_name"] for row in csv.DictReader(f)]


def yamnet_scores(wav, session):
    """0.244초마다의 점수표 (칸 수, 521). 조용한 칸은 0으로 둔다."""
    name = session.get_inputs()[0].name
    half = WIN // 2
    padded = np.pad(wav, (half, half))
    rows = []
    for start in range(0, len(wav), HOP):  # start는 원래 소리에서 이 창의 가운데
        chunk = padded[start:start + WIN]
        chunk = np.pad(chunk, (0, WIN - len(chunk))).astype(np.float32)
        if np.sqrt(np.mean(chunk ** 2)) < QUIET_RMS:
            rows.append(np.zeros(521, np.float32))
        else:
            rows.append(session.run(["scores"], {name: chunk})[0][0])
    return np.array(rows, np.float32).reshape(-1, 521)


def _runs(track, start, keep):
    """start를 넘은 칸에서 앞뒤로 keep까지 넓힌 구간들 [i, j)."""
    out, i = [], 0
    while i < len(track):
        if track[i] < keep:
            i += 1
            continue
        j = i
        while j < len(track) and track[j] >= keep:
            j += 1
        if (track[i:j] >= start).sum() >= MIN_STEPS:
            if out and (i - out[-1][1]) * HOP / SR <= BRIDGE:
                out[-1] = (out[-1][0], j)
            else:
                out.append((i, j))
        i = j
    return out


def find_sounds(scores, names, duration, start=START, keep=KEEP):
    """소리 종류마다 따로 구간을 찾는다. 그래서 서로 겹칠 수 있다."""
    index = {n: i for i, n in enumerate(names)}
    step = HOP / SR
    out = []
    for broad, broad_labels, details in GROUPS:
        tracks = {n: scores[:, [index[x] for x in labels]].max(axis=1) for n, labels in details.items()}
        everything = list(tracks.values())
        if broad_labels:
            everything.append(scores[:, [index[x] for x in broad_labels]].max(axis=1))
        whole = np.max(everything, axis=0)
        for i, j in _runs(whole, start, keep):
            found = [(n, float(t[i:j].max())) for n, t in tracks.items() if t[i:j].max() >= SPECIFIC]
            found.sort(key=lambda x: -x[1])
            out.append({
                "start": round(max(0.0, (i - 0.5) * step), 2),
                "end": round(min(duration, (j - 0.5) * step), 2),
                "label": found[0][0] if found else broad,
                "group": broad,
                "also": [n for n, _ in found[1:]],
                "score": round(float(whole[i:j].max()), 2),
            })
    return sorted(out, key=lambda s: (s["start"], s["end"]))
