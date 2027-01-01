"""진행자를 사진으로 알아보게 한다. 사진은 VLM에 묶음과 함께 보내고, 이름은 VLM이 아니라 이 코드가 해설에 넣는다.

사진은 서버의 메모리에서 임시 파일로 분석 프로그램에 한 번 건네고 바로 지운다. 결과 폴더에는 이름만 남는다.
"""

import base64
import json
import os
import re
import secrets
import tempfile
import threading
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path

from jobs import Refused

ENV = "VLM_HOST"  # 건네는 임시 파일의 경로
BIG = 1 << 20  # 사진 하나의 가장 큰 크기. 화면이 줄여서 보낸다
USUAL = "스트리머"  # 이름을 적지 않았을 때 부르는 말
MARK = re.compile(r"\[\s*진행자\s*\]")
# 이름의 받침에 따라 바뀌는 조사: (받침 있음, 받침 없음)
PAIRS = {"이": ("이", "가"), "가": ("이", "가"), "은": ("은", "는"), "는": ("은", "는"), "을": ("을", "를"), "를": ("을", "를"),
         "과": ("과", "와"), "와": ("과", "와"), "으로": ("으로", "로"), "로": ("으로", "로")}
TAIL = re.compile(MARK.pattern + r"(?:(으로|[이가은는을를과와로])(?![가-힣])|(으로|[과와로])(?=[는도의만]|부터|써))?")
# 진행자가 보이는데 표시 없이 이렇게 부른 해설은 잘못 부른 것일 수 있다
VAGUE = re.compile(r"남자|여자|남성|여성|그녀|사람|인물|캐릭터|아바타|소녀|소년")
SHAPE = {"type": "object", "properties": {"seen": {"type": "string", "enum": ["yes", "no", "unsure"]}, "where": {"type": "string"}},
         "required": ["seen", "where"]}


def closed(name):
    """마지막 글자의 받침. 0이면 없고 8이면 ㄹ이다. 한글이 아니면 흔한 읽기로 짐작한다."""
    last = name[-1:].lower()
    if "가" <= last <= "힣":
        return (ord(last) - ord("가")) % 28
    return 8 if last and last in "178l" else 1 if last and last in "036mn" else 0


def call(text, name):
    """해설의 [진행자]를 이름으로 바꾸고 조사를 맞춘다."""
    end = closed(name)

    def put(found):
        tail = found[1] or found[2] or ""
        if tail in ("로", "으로"):
            return name + ("으로" if end not in (0, 8) else "로")
        return name + (PAIRS[tail][0 if end else 1] if tail else "")
    return TAIL.sub(put, text)


@dataclass
class Host:
    name: str
    picture: bytes = field(repr=False)

    def parts(self):
        """묶음 앞에 붙여 보낼 것. 답의 모양을 알려 주는 말도 여기에만 있어 사진이 없으면 보내지 않는다."""
        return [{"type": "text", "text":
                 f"[진행자 사진]\n이 방송의 진행자다. 이름: {self.name}\n사람일 수도, 아바타일 수도 있다. 알아보는 데만 쓰는 사진이고 지금 장면이 아니다."},
                {"type": "image", "mime_type": "image/jpeg", "data": base64.b64encode(self.picture).decode()},
                {"type": "text", "text":
                 "답의 host.seen: 이번 묶음의 프레임에 사진과 같은 진행자가 보이면 yes, 안 보이면 no, 확실하지 않으면 unsure\n"
                 "답의 host.where: 보이는 자리를 '왼쪽 아래'처럼 짧게. 안 보이면 빈 글\n"
                 "say의 text에서 진행자를 가리키는 자리에는 [진행자]라고 쓴다. 이름은 프로그램이 넣는다.\n"}]

    def shape(self, whole):
        """답의 모양에 host를 더한다. 누구인지 먼저 정하고 해설을 쓰게 맨 앞에 둔다."""
        return {**whole, "properties": {"host": SHAPE, **whole["properties"]}, "required": ["host", *whole["required"]]}

    def line(self, one):
        return {**one, "text": call(one["text"], self.name), "host": bool(MARK.search(one["text"]))}


def note(got):
    """답의 host를 저장할 모양으로. 모양이 다르면 모르는 것으로 둔다."""
    got = got if isinstance(got, dict) else {}
    seen, where = got.get("seen"), got.get("where")
    return {"seen": seen if seen in ("yes", "no", "unsure") else "unsure", "where": where.strip()[:40] if isinstance(where, str) else ""}


def vague(answer):
    """진행자가 보인다고 답하고도 표시 없이 '남자', '캐릭터'처럼 부른 해설이 있는가. 다른 사람 이야기일 수도 있어 확인할 것으로만 센다."""
    return (answer.get("host") or {}).get("seen") == "yes" and any(
        not x.get("host") and VAGUE.search(x["text"]) for x in answer.get("lines") or [])


def hand(host):
    """분석 프로그램에 건넬 임시 파일. 없으면 None."""
    if not host:
        return None
    fd, file = tempfile.mkstemp(prefix="host-", suffix=".json")
    with open(fd, "w", encoding="utf-8") as out:
        json.dump({"name": host.name, "picture": base64.b64encode(host.picture).decode()}, out, ensure_ascii=False)
    return Path(file)


def drop(file):
    if file:
        with suppress(OSError):
            file.unlink(missing_ok=True)


def taken():
    """건네받은 진행자. 읽고 바로 지운다."""
    file = os.environ.pop(ENV, "")
    if not file:
        return None
    try:
        got = json.loads(Path(file).read_text(encoding="utf-8"))
        return Host(got["name"], base64.b64decode(got["picture"]))
    finally:
        drop(Path(file))


class Hosts:
    """화면이 보낸 사진을 분석을 시작할 때까지만 메모리에 둔다."""

    def __init__(self, keep=4):
        self.keep, self.lock, self.pictures = keep, threading.Lock(), {}

    def put(self, picture):
        if not picture.startswith(b"\xff\xd8\xff"):
            raise Refused(400, "진행자 사진을 읽을 수 없습니다.")
        mark = secrets.token_hex(8)
        with self.lock:
            self.pictures[mark] = picture
            while len(self.pictures) > self.keep:
                self.pictures.pop(next(iter(self.pictures)))
        return mark

    def take(self, ask):
        """분석 설정에 든 {"id", "name"}. 없으면 None."""
        if ask is None:
            return None
        if not isinstance(ask, dict) or not isinstance(ask.get("id"), str) or not isinstance(ask.get("name", ""), str):
            raise Refused(400, "진행자 설정을 읽을 수 없습니다.")
        name = ask.get("name", "").strip() or USUAL
        if len(name) > 20 or not name.isprintable() or re.search(r"[\[\]]", name):
            raise Refused(400, "진행자 이름은 20글자까지이고 [ ]는 쓸 수 없습니다.")
        with self.lock:
            picture = self.pictures.pop(ask["id"], None)
        if not picture:
            raise Refused(400, "진행자 사진이 사라졌습니다. 다시 시작해 주세요.")
        return Host(name, picture)
