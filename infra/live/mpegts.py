"""MPEG-TS 조각에서 첫 화면을 찾고 시각을 옮겨요. 다시 압축하지 않아서 화면과 소리는 그대로예요."""

import hashlib

SIZE = 188
WRAP = 2**33  # 시각은 33비트이고 1초가 90000이에요.


def packets(data):
    """(패킷 자리, 내용이 시작하는 자리, 내용이 있는지, PES가 시작하는지)"""
    for at in range(0, len(data) - SIZE + 1, SIZE):
        if data[at] != 0x47:
            raise ValueError("MPEG-TS가 아니에요")
        flags = data[at + 3]
        body = at + 4 + (1 + data[at + 4] if flags & 0x20 else 0)
        full = bool(flags & 0x10) and body < at + SIZE
        yield at, body, full, full and data[at + 1] & 0x40 and data[body : body + 3] == b"\0\0\1"


def get_time(data, i):
    a, b, c, d, e = data[i : i + 5]
    return (a >> 1 & 7) << 30 | b << 22 | c >> 1 << 15 | d << 7 | e >> 1


def set_time(data, i, value):
    data[i] = data[i] & 0xF1 | value >> 30 << 1
    data[i + 1] = value >> 22 & 255
    data[i + 2] = (value >> 15 & 127) << 1 | 1
    data[i + 3] = value >> 7 & 255
    data[i + 4] = (value & 127) << 1 | 1


def first_picture(data):
    """첫 화면의 (시각, 지문)이에요. 두 서버가 받은 조각이 같은지 이것으로 알아요."""
    pid = pts = None
    digest = hashlib.md5(usedforsecurity=False)
    for at, body, full, starts in packets(data):
        here = (data[at + 1] & 31) << 8 | data[at + 2]
        if starts and data[body + 3] & 0xF0 == 0xE0 and data[body + 7] & 0x80:
            if pid is not None:
                break
            pid, pts = here, get_time(data, body + 9)
            digest.update(data[body + 9 + data[body + 8] : at + SIZE])
        elif full and here == pid:
            digest.update(data[body : at + SIZE])
    if pid is None:
        raise ValueError("화면이 없는 조각이에요")
    return pts, digest.hexdigest()


def move_time(data, shift):
    """모든 시각(PCR, PTS, DTS)에 shift를 더해요."""
    if not shift:
        return data
    out = bytearray(data)
    for at, body, _, starts in packets(data):
        if data[at + 3] & 0x20 and data[at + 4] and data[at + 5] & 0x10:
            i = at + 6
            clock = int.from_bytes(data[i : i + 4], "big") << 1 | data[i + 4] >> 7
            clock = (clock + shift) % WRAP
            out[i : i + 4] = (clock >> 1).to_bytes(4, "big")
            out[i + 4] = (clock & 1) << 7 | data[i + 4] & 127
        if starts:
            for flag, i in ((0x80, body + 9), (0x40, body + 14)):
                if data[body + 7] & flag:
                    set_time(out, i, (get_time(data, i) + shift) % WRAP)
    return bytes(out)
