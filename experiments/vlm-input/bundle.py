"""프레임, 화면 글자, 말, 소리를 15초마다 VLM에 넘길 묶음으로 저장한다. 모델과 영상 없이 시각과 값만 다룬다."""

import json
import re
import unicodedata
from collections import deque
from difflib import SequenceMatcher

import cv2

from common import PACE, PUBG
from flow import DELAY, MARGIN, RECENT, SLOT, THINK, History, choose_cut, find_slots, hold

NEAR = 0.3  # 이 안의 프레임은 같은 그림으로 본다
KEEP = 5.0  # 늦게 확정되는 일을 위해 지난 프레임을 들고 있는 시간
WIDTH = 1280
SHORT_SOUND = 5.0  # 이보다 짧은 소리(총소리 등)는 둘로 나누면 두 번 난 것처럼 읽힌다

CARRY = 8  # 요청하지 않은 묶음에서 다음 요청으로 넘기는 프레임 수
CARRY_TEXT = 1500  # 함께 넘기는 사건 글자와 말의 글자 수
SHORT = 5.0  # 자주 넘길 때 해설 하나의 길이. 짧을수록 목소리가 빨리 나오고 들어갈 자리도 많다
FACTS = 5  # 다시 알려 주는 지난 사건 수

AGAIN = {"사건": 3.0, "채팅": 3.0, "화면": 1.0, "칸": 3.0}  # 앞 묶음에서 이미 보낸 글이 이 안에 다시 읽히면 이어진 글이다
NAMED = 8.0  # 누가 죽었는지 적힌 글은 이 안에 다시 읽히면 같은 일이다. OCR이 몇 초 놓칠 때가 있다
PIECE = 1.5  # 이보다 잠깐 보인 토막만 옆의 온전한 글에 붙인다
LOOKS = str.maketrans("oqdiljzsbg", "0001112589")  # OCR이 자주 헷갈리는 글자
KINDS = ("사건", "채팅", "화면", "칸")  # 칸은 사용자가 정한 범위에서 읽은 글. 채팅·화면으로 나누지 않고 칸 이름을 붙인다
CLOCK = re.compile(r"\W*\d{1,2}([:.]\d\d){1,2}\W*")  # 1초마다 바뀌는 남은 시간


# ---- 화면 글자 ----

def fold(text):
    """띄어쓰기·문장부호·헷갈리는 글자를 없앤, 비교할 때만 쓰는 꼴. 한글은 자모로 푼다."""
    text = re.sub(r"[\W_]+", "", text.lower().translate(LOOKS))
    return unicodedata.normalize("NFD", text)


def alike(a, b):
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def covered(small, big):
    """small의 글자 가운데 big에 순서대로 들어 있는 비율."""
    found = SequenceMatcher(None, small, big, autojunk=False).get_matching_blocks()
    return sum(m.size for m in found if m.size > 1) / max(1, len(small))


class Sorter:
    def __init__(self, size, rules=None):
        self.w, self.h = size
        rules = rules or json.loads((PUBG / "text.json").read_text(encoding="utf-8"))
        self.events = {kind: re.compile(how, re.I) for kind, how in rules["사건"].items()}
        chat = rules["채팅"]
        self.left, self.tall, self.said = chat["왼쪽 끝"], chat["위아래"], re.compile(chat["말"])

    def read(self, row):
        """OCR 한 줄에 종류와, 비교에 쓸 값을 붙인다."""
        text, (x0, y0, _, _) = row["text"], row["box"]
        inside = self.left[0] <= x0 / self.w <= self.left[1] and self.tall[0] <= y0 / self.h <= self.tall[1]
        what = next((k for k, how in self.events.items() if how.search(text)), None)
        kind = "채팅" if inside or self.said.search(text.strip()) else "사건" if what else "화면"
        if "area" in row:
            if kind == "채팅":  # "저 방금 기절했어요" 같은 채팅을 일어난 일로 보지 않는다
                what = None
            kind = "칸"
        one = {**row, "kind": kind, "what": what if kind in ("사건", "칸") else None, "fold": fold(text),
               "digits": "".join(re.findall(r"\d", text)), "who": "", "left": None}
        if one["what"] in ("기절", "사망", "치임"):
            left = re.search(r"(\d+)\s*[l1I]e", text)
            # 배틀그라운드 이름은 영문·숫자뿐이라, 동사 바로 앞의 영문 덩어리가 당한 사람이다
            who = re.search(r"([\w.\-]*[A-Za-z0-9_\-])\W*[^\x00-\x7f]{0,3}(?:\([^)]*\))?\s*(?:기절|기철|제절|사망|살해|[절기결망]했습|차로)", text, re.A)
            one["left"], one["who"] = left and left[1], fold(who[1]) if who else ""
        return one


def together(a, b):
    """두 글이 같은 때에 같은 칸의 다른 줄에 떠 있었나. 그렇다면 비슷해도 다른 글이다."""
    return (min(a["end"], b["end"]) - max(a["start"], b["start"]) > 0
            and abs(a["box"][0] - b["box"][0]) < 40 and abs(a["box"][1] - b["box"][1]) > 12)


def laugh(row):
    """ㅋㅋㅋ처럼 한 글자만 되풀이한 글. 누구나 쓰므로 다른 글의 토막으로 보지 않는다."""
    return len(set(row["fold"])) == 1 and len(row["fold"]) > 1


def again(a, b):
    """사용자가 정한 칸에서 b가 a를 다시 읽은 것인가. 어느 쪽으로 밀려 올라가는 칸인지 모르므로 방향은 보지 않는다."""
    if a["what"] != b["what"] or together(a, b):
        return False
    if CLOCK.fullmatch(a["text"]) and CLOCK.fullmatch(b["text"]):
        return abs(a["box"][0] - b["box"][0]) < 40 and abs(a["box"][1] - b["box"][1]) < 12
    if len(a["fold"]) < 6 or laugh(a) or laugh(b):  # 짧은 글은 다른 사람도 똑같이 쓴다. 같은 자리에 있을 때만 같은 글이다
        return a["fold"] == b["fold"] and abs(a["box"][1] - b["box"][1]) < 12
    return a["digits"] == b["digits"] and alike(a["fold"], b["fold"]) >= 0.85


def same(a, b):
    """b는 a보다 나중에 읽은 글이다. 둘이 같은 글을 다시 읽은 것인가."""
    if a["kind"] != b["kind"] or a.get("area") != b.get("area"):
        return False
    if a["kind"] == "칸" and not (a["what"] and b["what"]):
        return again(a, b)
    if a["kind"] == "화면":  # 숫자는 한 글자만 달라도 다른 값이라 똑같을 때만 합친다
        return (a["text"].replace(" ", "") == b["text"].replace(" ", "") and b["start"] - a["end"] <= 3
                and abs(a["box"][0] - b["box"][0]) < 40 and abs(a["box"][1] - b["box"][1]) < 40)
    if a["kind"] == "채팅":  # 채팅은 위로만 올라간다. 아래에 다시 나오면 새로 쓴 글이다
        if together(a, b) or b["box"][1] > a["box"][1] + 12:
            return False
        if laugh(a) and laugh(b):
            return a["fold"][0] == b["fold"][0] and abs(len(a["fold"]) - len(b["fold"])) <= 1
        return a["fold"] == b["fold"] or (
            a["digits"] == b["digits"] and len(a["fold"]) >= 6 and alike(a["fold"], b["fold"]) >= 0.85)
    if a["what"] != b["what"]:  # 기절과 사망은 같은 사람이어도 다른 일이다
        return False
    if a["who"] and b["who"]:
        if a["left"] and b["left"] and a["left"] != b["left"]:  # 남은 사람 수가 다르면 다른 죽음이다
            return False
        if a["who"] != b["who"] and (together(a, b) or alike(a["who"], b["who"]) < 0.6):
            return False
        return alike(a["fold"], b["fold"]) >= 0.6
    return a["digits"] == b["digits"] and not together(a, b) and alike(a["fold"], b["fold"]) >= 0.8


def piece(small, big):
    """나타나거나 사라지는 동안 잘려 읽힌 토막인가. 온전한 글과 같은 자리에 이어서 떠 있어야 한다."""
    if small.get("area") != big.get("area"):
        return False
    a, b = small["box"], big["box"]
    if big["kind"] == "화면":  # 85생존은 65생존의 토막이 아니다. 숫자까지 그대로 들어 있어야 한다
        inside = (small["text"].replace(" ", "") in big["text"].replace(" ", "")
                  and set(re.findall(r"\d+", small["text"])) <= set(re.findall(r"\d+", big["text"])))
    else:
        inside = covered(small["fold"], big["fold"]) >= 0.75 and not (
            small["left"] and big["left"] and small["left"] != big["left"])
    if big["kind"] == "칸" and not big["what"]:  # 9킬은 10킬의 토막이 아니다
        inside = inside and set(re.findall(r"\d+", small["text"])) <= set(re.findall(r"\d+", big["text"]))
    return (len(small["fold"]) < len(big["fold"]) * 0.9
            and small["end"] - small["start"] <= PIECE
            and max(small["start"] - big["end"], big["start"] - small["end"]) <= 1.0
            and b[1] - 12 <= (a[1] + a[3]) / 2 <= b[3] + 12 and a[0] >= b[0] - 25 and a[2] <= b[2] + 25
            and not small["text"].strip().isdecimal() and not laugh(small)
            and (small["what"] in (None, "조각") or small["what"] == big["what"])
            and inside)


class Texts:
    """같은 글을 여러 번 읽은 것을 합치고, 앞 묶음에서 보낸 글이 이어지면 다시 보내지 않는다."""

    def __init__(self, sorter):
        self.sorter, self.known = sorter, []

    def close(self, rows, cut):
        """cut 전에 나타난 글을 합쳐 (새 글, 앞 묶음에서 이어진 글 수)로 준다."""
        for row in sorted((self.sorter.read(r) for r in rows), key=lambda r: (r["start"], r["box"][1])):
            home = next((g for g in reversed(self.known) if self.fits(g, row)), None)
            if home is None:
                home = {"rows": [], "sent": None, "again": False, "since": 0.0, "new": False}
                self.known.append(home)
            home["rows"].append(row)
            home["again"] |= home["sent"] is not None
        self.gather()
        fresh, again = {k: [] for k in KINDS}, sum(g["again"] for g in self.known)
        for group in self.known:
            group["new"] = group["sent"] is None
            if group["new"]:
                best = self.best(group)
                group["sent"] = best["fold"]
                fresh[best["kind"]].append({
                    "start": max(group["since"], min(r["start"] for r in group["rows"])),
                    # 묶음 끝에도 떠 있던 글은 언제 사라질지 아직 모르므로 묶음 끝까지만 적는다
                    "end": min(cut, max(r["end"] for r in group["rows"])),
                    "text": best["text"], "score": best["score"], "y": best["box"][1],
                    **({"what": best["what"]} if best["kind"] in ("사건", "칸") else {}),
                    **({"area": best["area"], "order": best["order"]} if best["kind"] == "칸" else {})})
            group["again"] = False
            group["rows"] = group["rows"][-6:]
        self.known = [g for g in self.known if max(r["end"] for r in g["rows"]) >= cut - NAMED]
        for kind in KINDS:
            fresh[kind].sort(key=lambda r: (r["start"], r.get("order", 0), r.pop("y")))
        return fresh, again

    def skipped(self, cut):
        """이 묶음은 VLM에 가지 않았다. 아직 떠 있는 채팅·화면 글은 다음 묶음에서 새로 보낸다. 사건과 정한 칸의 글은 따로 넘긴다."""
        for group in [g for g in self.known if g["new"] and g["rows"][0]["kind"] in ("채팅", "화면")]:
            if max(r["end"] for r in group["rows"]) > cut:
                group.update(sent=None, since=cut)
            else:
                self.known.remove(group)

    @staticmethod
    def apart(group, row):
        """다시 읽힌 것으로 보기에는 너무 오래 떨어져 있나. 붕대를 잇달아 쓰면 같은 글이 또 나온다."""
        last = max(r["end"] for r in group["rows"])
        return row["start"] - last > (NAMED if row["who"] else AGAIN[row["kind"]])

    def fits(self, group, row):
        if self.apart(group, row):
            return False
        if group["sent"] is not None:
            if len(row["fold"]) > len(group["sent"]) * 1.3:  # 토막만 보냈다면 온전한 글은 새로 보낸다
                return False
        # 같은 때 다른 줄에 있던 글이 이미 들어 있으면, 그 줄의 글이지 이 줄의 글이 아니다
        if row["kind"] in ("채팅", "칸") and any(together(r, row) for r in group["rows"]):
            return False
        return any(same(r, row) or piece(row, r) for r in group["rows"])

    def gather(self):
        """먼저 읽힌 토막을 뒤에 온전히 읽힌 글에 넘긴다."""
        for small in [g for g in self.known if g["sent"] is None]:
            for big in self.known:
                if big is not small and big["sent"] is None and all(
                        any(piece(r, b) for b in big["rows"]) for r in small["rows"]):
                    big["rows"] += small["rows"]
                    self.known.remove(small)
                    break
        # 사이에 잘못 읽힌 줄로 둘로 나뉜 같은 사건을 잇는다
        events = [g for g in self.known if g["sent"] is None and g["rows"][0]["what"]]
        for i, one in enumerate(events):
            for two in events[i + 1:]:
                pairs = [(a, b) if a["start"] <= b["start"] else (b, a) for a in one["rows"] for b in two["rows"]]
                if (any(same(a, b) for a, b in pairs) and not any(together(a, b) for a, b in pairs)
                        and not any(a["left"] and b["left"] and a["left"] != b["left"] for a, b in pairs)
                        and not self.apart(one, min(two["rows"], key=lambda r: r["start"]))):
                    two["rows"] = sorted([*one["rows"], *two["rows"]], key=lambda r: r["start"])
                    self.known.remove(one)
                    break

    @staticmethod
    def best(group):
        """거의 온전히 읽힌 것 가운데 점수가 가장 높은 것. 짧은 토막은 점수가 높아도 고르지 않는다."""
        longest = max(len(r["fold"]) for r in group["rows"])
        return max((r for r in group["rows"] if len(r["fold"]) >= longest * 0.85), key=lambda r: r["score"])


# ---- 묶기 ----

def reasons(frame):
    """프레임을 함께 쓰는 일은 그림과 최대 0.3초 어긋난다. 그림과 다른 말로 읽히지 않게 그 시각을 적는다."""
    return "추가 이유: " + " / ".join(dict.fromkeys(
        e["what"] + (f"({e['frame_t']:.1f}초)" if abs(e["frame_t"] - frame["t"]) > 0.05 else "") for e in frame["why"]))


def timeline(frames, earlier, texts, speech, sounds):
    """시간 순서로 늘어놓은 줄. 같은 때에 나타난 글은 한 줄에 모은다."""
    lines = []
    for f in frames:
        lines.append((f["t"], 0, f"[프레임 {f['t']:.1f}초]" + ("\n" + reasons(f) if f["why"] else "")))
    for e in earlier:
        lines.append((e["t"], 0, f"[이미 보낸 프레임 {e['t']:.1f}초] {reasons(e)}"))
    for r in texts["사건"]:
        lines.append((r["start"], 1, f"[사건 {r['start']:.1f}초] {r['text']}"))
    areas = texts.get("칸", [])
    for at, order, area in sorted({(r["start"], r["order"], r["area"]) for r in areas}):
        here = [r for r in areas if (r["start"], r["area"]) == (at, area)]
        lines.append((at, 1 + order / 100, f"[{area} {at:.1f}초] " + " / ".join(r["text"] for r in here)))
    for s in speech:
        lines.append((s["start"], 2, f"[말 {s['start']:.1f}~{s['end']:.1f}초] {s['who']}: {s['text']}"))
    for s in sounds:
        lines.append((s["start"], 3, f"[소리 {s['start']:.1f}~{s['end']:.1f}초] {s['text']}"))
    for order, kind in ((4, "채팅"), (5, "화면")):
        for at in sorted({r["start"] for r in texts[kind]}):
            lines.append((at, order, f"[{kind} {at:.1f}초] " + " / ".join(r["text"] for r in texts[kind] if r["start"] == at)))
    return [text for _, _, text in sorted(lines, key=lambda x: x[:2])]


def written(one):
    """VLM에 글로 들어갈 내용. 지난 일을 먼저 알려 주고 이번 묶음을 시간 순서로 적는다."""
    lines, history = [], one["history"]
    if history["memo"]:
        lines += ["[지금까지의 상황] 전에 한 설명을 줄인 것이라 틀렸을 수 있음", history["memo"]]
    if history["recent"]:
        lines.append("[바로 앞에 설명한 것] 틀렸을 수 있으니 이번 화면이 우선")
        lines += [f"{x['start']:.1f}~{x['end']:.1f}초: {'(아직 답이 오지 않음)' if x['say'] is None else x['say']}"
                  for x in history["recent"]]
    if one["facts"]:
        lines.append("[화면 글자로 확인한 지난 사건]")
        lines += [f"{x['start']:.1f}초 {x['text']}" for x in one["facts"]]
    parts = [(p["start"], [f"[{'해설을 만들지 못한' if p.get('failed') else '앞'} 장면] {p['start']:.1f}~{p['end']:.1f}초. " +
                           ("아직 필요한 것은 이번에 말한다" if p.get("failed") else "앞에서 맡은 부분이라 상황을 아는 데만 쓰고 해설하지 않는다"),
                           *timeline(p["frames"], [], p["texts"], p["speech"], p["sounds"])]) for p in one["context"] or []]
    if old := one["carried"]:
        begin = min((x[k] for some, k in ((old["frames"], "t"), (old["texts"], "start"), (old["speech"], "start")) for x in some), default=0.0)
        parts.append((begin, ["[해설하지 않고 지나간 것]" + (" 아직 필요한 것은 이번에 말한다" if one["context"] is not None else ""), *timeline(
            old["frames"], old["earlier"], {"사건": [r for r in old["texts"] if "area" not in r], "채팅": [], "화면": [], "칸": [r for r in old["texts"] if "area" in r]}, old["speech"], [])]))
    lines += [x for _, some in sorted(parts, key=lambda p: p[0]) for x in some]
    if one["before"]:
        lines += ["[이미 보낸 장면]", f"[프레임 {one['before']['t']:.1f}초]"]
    most = SHORT if one["context"] is not None else float("inf")
    lines.append("[해설할 자리] " + ", ".join(
        f"{x['start']:.1f}~{x['end']:.1f}초({x['end'] - x['start']:.1f}초, {int(min(most, x['end'] - x['start']) * PACE)}자까지)" for x in one["slots"]) + ("" if one["context"] is None else ". 이번에는 하나만 말한다"))
    rest = f" ({one['end']:.1f}~{one['sent']:.1f}초는 다음에 보여 줌)" if one["sent"] - one["end"] > 0.05 else ""
    lines.append(f"[이번 묶음] {one['start']:.1f}~{one['end']:.1f}초{rest}")
    lines += timeline(one["frames"], one["earlier"], one["texts"], one["speech"], one["sounds"])
    return "\n".join(lines) + "\n"


def nothing():
    return {"from": [], "frames": [], "earlier": [], "texts": [], "speech": [], "lost": 0}


def bare(x):
    """그림 자체를 뺀, 파일에 적을 내용."""
    if isinstance(x, dict):
        return {k: bare(v) for k, v in x.items() if k != "jpg"}
    return [bare(v) for v in x] if isinstance(x, list) else x


def talkative(carry):
    """정한 칸이 있으면 글이 가장 많은 칸의 가장 오래된 글. 채팅 칸이 넘쳐 드물게 나오는 다른 칸의 글을 밀어내지 않게 한다."""
    size = {}
    for r in carry["texts"]:
        if "area" in r:
            size[r["area"]] = size.get(r["area"], 0) + len(r["text"])
    if not size or max(size.values()) < sum(len(s["text"]) for s in carry["speech"]):
        return None
    most = max(size, key=size.get)
    return next(r for r in carry["texts"] if r.get("area") == most)


class Bundler:
    """feed로 프레임을 넣고, 글·말·소리는 texts·speech·sounds에 덧붙인다(라이브에서는 알게 된 때마다).
    voices는 글로 받아쓰지 못했어도 목소리가 들린 구간이다. 해설이 겹치지 않게 말과 똑같이 피한다.

    어느 묶음에 넣나. 셋 다 넣은 것은 목록에서 지우므로 빠지거나 두 번 들어가지 않는다.
    - 말: 끝난 묶음. 자를 때 하고 있던 말과 끝맺지 않은 문장은 통째로 다음 묶음으로 간다.
    - 글: 처음 나타난 묶음. 다음 묶음까지 떠 있거나 줄만 바뀌어 다시 읽혀도 또 보내지 않는다.
    - 소리: 짧으면 시작한 묶음. 음악처럼 길면 묶음마다 그 안의 부분만 나눠 넣는다.
    """

    def __init__(self, out, size, every=2.0, limit=8, start=0.0, think=THINK, span=DELAY):
        """span: 넘기는 간격. DELAY보다 짧으면 그 앞의 장면도 함께 보여 줘서 VLM은 늘 DELAY초를 본다."""
        self.out, self.every, self.limit, self.think, self.span = out, every, limit, think, span
        self.past = []  # 앞 장면으로 다시 보여 줄 지난 묶음
        self.texts, self.speech, self.sounds, self.voices = [], [], [], []
        self.reader, self.history = Texts(Sorter(size)), History(RECENT if span >= DELAY else 2 * RECENT)
        self.start = self.origin = self.next = start
        self.ring = deque()  # 지난 프레임. JPEG로 KEEP초만 들고 있는다
        self.times, self.hits, self.scenes = deque(), [], []  # 자를 곳을 고를 때만 쓴다
        self.frames, self.waiting, self.lost, self.sent = [], [], [], []
        self.carry, self.tail, self.facts = nothing(), None, deque(maxlen=FACTS)
        self.buffers = []

    def feed(self, t, image, found=(), events=(), changed=False):
        """프레임 하나와, 이 프레임까지 보고 확정한 일들. 다 차서 넘기면 그 묶음의 index 줄을 준다."""
        if image.shape[1] > WIDTH:
            image = cv2.resize(image, (WIDTH, round(image.shape[0] * WIDTH / image.shape[1])), interpolation=cv2.INTER_AREA)
        now = {"t": t, "jpg": cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes(),
               "found": list(found)}
        self.ring.append(now)
        self.times.append(t)
        while self.ring[0]["t"] < t - KEEP:
            self.ring.popleft()
            self.times.popleft()
        if changed:
            self.scenes.append(t)
        for why in events:
            if why["kind"] == "pixel":
                self.hits.append(why["t"])
            shot = next((f for f in self.ring if abs(f["t"] - why["frame_t"]) < 0.002), None)
            if shot:
                self.waiting.append((why, shot))
            else:
                self.lose(why, f"{KEEP:.0f}초보다 오래된 프레임이라 남아 있지 않음")
        done = None
        if t - self.start >= self.span - 1e-6:
            cut, why = choose_cut(self.start, t, self.times, self.speech, self.voices, self.hits, self.scenes, self.span)
            done = self.close(round(cut, 3), round(t, 3), why)
        if t + 1e-6 >= self.next:
            self.frames.append({**now, "base": True, "why": []})
            self.next = self.origin + (int((t - self.origin) / self.every + 1e-6) + 1) * self.every
        return done

    def answer(self, n, say, memo, took=None, lines=None, host=None):
        """VLM의 답이 왔을 때 부른다. 다음에 넘기는 묶음부터 들어간다. took은 답이 오는 데 걸린 초, lines는 말할 시각을 나눈 해설들, host는 진행자를 알아봤는지다."""
        self.history.save(n, say, memo)
        (self.out / f"{n:03d}" / "answer.json").write_text(
            json.dumps({"say": say, **({"lines": lines} if lines is not None else {}), **({"host": host} if host else {}), "memo": memo, "took": took}, ensure_ascii=False, indent=1), encoding="utf-8")

    def failed(self, n):
        """답을 받지 못했다. 앞 장면으로 다시 보여 줄 때 해설했다고 하지 않는다."""
        for one in self.past:
            if one["n"] == n:
                one["failed"] = True

    def finish(self, end):
        """영상이 끝났다. 15초가 안 되어도 남은 것을 모두 담는다. 남은 것이 없으면 None."""
        if not (self.frames or self.waiting or self.texts or self.speech or self.sounds or self.lost):
            return None
        return self.close(round(end, 3), round(end, 3), "영상이 끝남", last=True)

    def lose(self, why, reason):
        self.lost.append({"why": why, "reason": reason})

    def place(self, frames, after, cut, last):
        """기다리던 일들을 프레임에 붙인다. 먼저 난 것부터 자리를 잡고, 가까운 일은 그 프레임을 함께 쓴다.

        after는 이미 찍어 둔 다음 묶음의 프레임이다.
        """
        later, earlier, extra = [], {}, 0
        for why, shot in sorted(self.waiting, key=lambda w: w[1]["t"]):
            t = shot["t"]

            def near(some):  # 일이 나기 전의 그림에는 그 일이 안 보이므로 함께 쓰지 않는다
                some = [f for f in some if abs(f["t"] - t) <= NEAR + 1e-6 and f["t"] >= why["t"] - 0.05]
                return min(some, key=lambda f: abs(f["t"] - t), default=None)

            if not last and t >= cut:
                later.append((why, shot))
            elif home := near(frames) or near(self.carry["frames"]):
                home["why"].append(why)
            elif home := near(self.sent):  # 앞에서 보낸 그림이다. 그림은 또 보내지 않고 이유만 적는다
                earlier.setdefault(home["t"], {**home, "why": []})["why"].append(why)
            elif not last and (near(after) or self.next - t <= NEAR + 1e-6):  # 다음 묶음의 기본 프레임과 같은 그림이다
                later.append((why, shot))
            elif extra < self.limit:
                extra += 1
                frames.append({**shot, "base": False, "why": [why]})
            else:
                self.lose(why, f"묶음당 추가 프레임 {self.limit}장을 넘음")
        self.waiting = later
        return list(earlier.values()), extra

    def close(self, cut, sent, reason, last=False):
        n, start = len(self.buffers) + 1, self.start
        frames = [f for f in self.frames if last or f["t"] < cut]
        after = [f for f in self.frames if not last and f["t"] >= cut]
        earlier, extra = self.place(frames, after, cut, last)
        frames.sort(key=lambda f: f["t"])
        self.frames, self.start = after, cut
        self.hits = [t for t in self.hits if t >= cut - 1]
        self.scenes = [t for t in self.scenes if t > cut]

        rows = [r for r in self.texts if last or r["start"] < cut]
        self.texts = [] if last else [r for r in self.texts if r["start"] >= cut]
        texts, again = self.reader.close(rows, cut)
        # 넘기는 순간(sent)까지 들은 말로 자리를 찾는다. 답이 오기 전에 지나갈 앞부분은 뺀다
        voices = [*self.voices, *self.speech]
        begin = max(start, sent - DELAY + self.think)
        often = self.span < DELAY
        if often and not (self.buffers and self.buffers[-1]["slots"] and self.buffers[-1]["slots"][-1]["end"] >= start - 0.05):
            begin = max(start - SLOT, sent - DELAY + self.think, self.origin)  # 묶음 사이에 걸쳐 둘로 나뉜 조용한 곳을 놓치지 않는다
        slots = [s for s in find_slots(voices, begin, sent) if s["end"] > start]
        self.voices = [{"start": v["start"], "end": v["end"]} for v in voices if v["end"] > cut - MARGIN - SLOT]
        # 화면에 까닭을 보여 주려고, 들렸지만 받아쓴 글이 없는 목소리를 남긴다
        heard = [{"start": max(start, v["start"]), "end": min(sent, v["end"])} for v in voices
                 if v["start"] < sent and v["end"] > start and "text" not in v and not any(
                     min(v["end"], s["end"]) - max(v["start"], s["start"]) > 0.3 * (min(sent, v["end"]) - v["start"]) for s in self.speech)]
        held = [] if last else hold(self.speech, start, cut, sent, voices)
        speech = [s for s in self.speech if last or s["end"] <= cut and s not in held]
        self.speech = [] if last else [s for s in self.speech if s["end"] > cut or s in held]
        sounds, rest = [], []
        for s in self.sounds:
            if not last and s["start"] >= cut:
                rest.append(s)
                continue
            end = min(s["end"], sent)  # 넘기는 때까지 들은 만큼만 안다
            sounds.append({**s, "end": end if last or end - s["start"] <= SHORT_SOUND else min(end, cut)})
            if not last and s["end"] > cut and s["end"] - s["start"] > SHORT_SOUND:
                rest.append({**s, "start": cut})
        self.sounds = rest

        skip = ""
        if not slots:
            skip = (f"남은 길이가 {SLOT:.0f}초보다 짧음" if sent - begin < SLOT
                    else f"{'받아쓰지 못한 것까지 ' if heard else ''}목소리가 이어져서 {SLOT:.0f}초 넘게 빈 곳이 없음") + (" (마지막이라 넘길 다음 묶음도 없음)" if last else "")
        self.past = [p for p in self.past if p["end"] > sent - DELAY]
        context = [p for p in self.past if p["n"] not in self.carry["from"]] if often else None  # 해설하지 않은 것은 carried로 간다
        one = {"n": n, "start": start, "end": cut, "sent": sent, "cut": reason, "asked": not skip, "skip": skip,
               "slots": slots, "frames": frames, "texts": texts, "speech": speech, "sounds": sounds, "voices": heard,
               "dropped": self.lost, "earlier": earlier, "continued": again, "before": None if skip or context else self.tail, "context": None if skip else context,
               "facts": [] if skip else list(self.facts), "history": {"memo": "", "recent": []} if skip else self.history.look(),
               "carried": self.carry if self.carry["from"] and not skip else None}
        self.lost = []
        folder = self.out / f"{n:03d}"
        folder.mkdir(parents=True, exist_ok=True)
        for f in [*frames, *(one["carried"] or nothing())["frames"], *(f for p in one["context"] or [] for f in p["frames"]), *([one["before"]] if one["before"] else [])]:
            f["file"] = f"{f['t']:08.3f}.jpg"
            (folder / f["file"]).write_bytes(f["jpg"])
        send = before = ""
        if not skip:
            raw = {k: [] for k in KINDS}
            for r in rows:
                raw[self.reader.sorter.read(r)["kind"]].append(r)
            send, before = written(one), written({**one, "texts": raw})
            (folder / "send.txt").write_text(send, encoding="utf-8", newline="\n")
        (folder / "bundle.json").write_text(
            json.dumps(bare(one), ensure_ascii=False, indent=1), encoding="utf-8")
        carried = len(one["carried"]["frames"]) if one["carried"] else 0
        self.pass_on(one)
        self.past.append({k: one[k] for k in ("n", "start", "end", "frames", "texts", "speech", "sounds")})
        done = {k: one[k] for k in ("n", "start", "end", "sent", "cut", "asked", "skip", "slots")}
        done |= {"frames": len(frames), "extra": extra, "carried": carried, "dropped": len(one["dropped"]),
                 "chars": len(send), "chars_before": len(before)}
        self.buffers.append(done)
        return done

    def pass_on(self, one):
        """다음 묶음이 알아야 할 것을 남긴다."""
        facts = [{"start": r["start"], "text": r["text"]} for r in one["texts"]["사건"] if r["what"] != "조각"]
        areas = [{k: r[k] for k in ("start", "text", "what", "area", "order")} for r in one["texts"]["칸"]]
        frames, carry = one["frames"], self.carry
        if one["asked"]:
            self.history.ask(one["n"], one["start"], one["end"])
            known = [r for r in [*carry["texts"], *areas] if r.get("what") not in (None, "조각")]
            self.facts.extend([*(r for r in carry["texts"] if "area" not in r), *facts,
                               *({"start": r["start"], "text": f"({r['area']}) {r['text']}"} for r in known)])
            self.sent = [{"n": one["n"], "t": f["t"], "file": f["file"]}
                         for f in [*carry["frames"], *frames] if f["t"] >= one["end"] - KEEP]
            if frames:
                self.tail = {"t": frames[-1]["t"], "jpg": frames[-1]["jpg"]}
            self.carry = nothing()
            return
        self.tail, self.sent = None, []
        self.reader.skipped(one["end"])
        carry["from"].append(one["n"])
        carry["earlier"] += one["earlier"]
        carry["frames"] += [f for i, f in enumerate(frames) if f["why"] or i == len(frames) - 1]
        carry["texts"] = sorted([*carry["texts"], *facts, *areas], key=lambda r: r["start"])
        carry["speech"] += one["speech"]
        # 말이 끝없이 이어지는 방송에서도 다음 요청이 커지지 않게, 덜 중요하고 오래된 것부터 뺀다
        while len(carry["frames"]) > CARRY:
            worst = max(carry["frames"][:-1], key=lambda f: (not f["why"], -f["t"]))
            carry["frames"].remove(worst)
            carry["lost"] += 1
        while sum(len(x["text"]) for x in [*carry["texts"], *carry["speech"]]) > CARRY_TEXT:
            if row := talkative(carry):
                carry["texts"].remove(row)
            else:
                oldest = min((k for k in ("texts", "speech") if carry[k]), key=lambda k: carry[k][0]["start"])
                carry[oldest].pop(0)
            carry["lost"] += 1
