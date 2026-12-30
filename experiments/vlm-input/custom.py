"""사용자가 화면에 그린 탐지 범위(커스텀 설정)를 확인하고 custom.json에 저장한다.

설정 하나: {"name", "ocr": [{"name", "box"}], "pixel": [{"name", "box", "percent"}], "object": box 또는 null}
box는 [왼쪽, 위, 오른쪽, 아래]이고 화면을 1로 본 비율이다. 그래서 화면 크기가 달라도 같은 자리를 가리킨다.
"""

import json
import math
import threading
import unicodedata
from pathlib import Path

from jobs import Refused

FILE = Path(__file__).resolve().parent / "custom.json"
MOST = 12  # 한 설정에 넣을 수 있는 칸 수. 글자 칸은 하나마다 읽는 시간이 든다
SMALL = 0.004  # 이보다 얇은 칸은 볼 픽셀이 거의 없다


def tidy(name, what):
    if not isinstance(name, str):
        raise Refused(400, f"{what} 이름이 글자가 아닙니다.")
    # 이름은 VLM에 넘기는 글의 [이름 12.0초] 자리에 들어가므로 그 꼴을 깨는 글자를 뺀다
    name = "".join(c for c in unicodedata.normalize("NFC", name) if c not in "[]" and not unicodedata.category(c).startswith("C"))
    name = " ".join(name.split())[:20].strip()
    if not name:
        raise Refused(400, f"{what} 이름을 적어 주세요.")
    return name


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def place(box, what):
    if not (isinstance(box, list) and len(box) == 4 and all(map(number, box))):
        raise Refused(400, f"{what}의 범위가 잘못됐습니다.")
    x0, y0, x1, y1 = (round(min(1.0, max(0.0, v)), 4) for v in box)
    if x1 - x0 < SMALL or y1 - y0 < SMALL:
        raise Refused(400, f"{what}의 범위가 너무 작습니다.")
    return [x0, y0, x1, y1]


def check(one):
    """화면에서 온 설정을 확인해 필요한 것만 남긴다. 잘못됐으면 Refused."""
    if not isinstance(one, dict):
        raise Refused(400, "설정을 읽을 수 없습니다.")
    done = {"name": tidy(one.get("name"), "설정"), "ocr": [], "pixel": [], "object": None}
    for kind, label in (("ocr", "글자 칸"), ("pixel", "픽셀 칸")):
        rows = one.get(kind, [])
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise Refused(400, f"{label}을 읽을 수 없습니다.")
        if len(rows) > MOST:
            raise Refused(400, f"{label}은 {MOST}개까지 넣을 수 있습니다.")
        for row in rows:
            name = tidy(row.get("name"), label)
            if any(name == x["name"] for x in done[kind]):
                raise Refused(400, f"{label} 이름이 겹칩니다: {name}")
            new = {"name": name, "box": place(row.get("box"), name)}
            if kind == "pixel":
                percent = row.get("percent")
                if not number(percent) or not 1 <= percent <= 100:
                    raise Refused(400, f"{name}의 픽셀 변화는 1에서 100 사이로 적어 주세요.")
                new["percent"] = round(percent)
            done[kind].append(new)
    if one.get("object") is not None:
        box = place(one["object"], "객체 탐지")
        done["object"] = None if box == [0, 0, 1, 1] else box
    return done


class Customs:
    def __init__(self, file=FILE):
        self.file, self.lock = file, threading.Lock()

    def all(self):
        """저장된 설정들. 손으로 고치다 깨진 것은 빼고 준다."""
        try:
            rows = json.loads(self.file.read_text(encoding="utf-8"))["customs"]
        except FileNotFoundError:
            return []
        except (OSError, ValueError, KeyError, TypeError) as why:
            raise Refused(500, f"custom.json을 읽지 못했습니다. 파일을 고치거나 지워 주세요. ({type(why).__name__})") from None
        good = []
        for row in rows if isinstance(rows, list) else []:
            try:
                good.append(check(row))
            except Refused:
                pass
        return good

    def find(self, name):
        """이름이 비었으면 None(기본 설정)."""
        if not name:
            return None
        if one := next((x for x in self.all() if x["name"] == name), None):
            return one
        raise Refused(404, f"저장된 설정이 없습니다: {name}")

    def save(self, one, was=""):
        """was는 고치기 전 이름. 비었으면 새로 만든다."""
        one = check(one)
        with self.lock:
            rows = self.all()
            at = next((i for i, x in enumerate(rows) if x["name"] == was), None) if was else None
            if any(x["name"] == one["name"] for i, x in enumerate(rows) if i != at):
                raise Refused(409, f"같은 이름의 설정이 있습니다: {one['name']}")
            if at is None:
                rows.append(one)
            else:
                rows[at] = one
            self.write(rows)
        return one

    def remove(self, name):
        with self.lock:
            rows = self.all()
            self.write([x for x in rows if x["name"] != name])

    def write(self, rows):
        part = self.file.with_name(self.file.name + ".part")
        part.write_text(json.dumps({"customs": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
        part.replace(self.file)
