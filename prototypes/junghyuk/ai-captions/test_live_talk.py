"""구글에 보내지 않는 시험. python test_live_talk.py"""
import json, socket, ssl, sys
sys.dont_write_bytecode = True
import live_talk as T

assert T.cut(" 어, 고맙습니다.", " 어, 고맙습니다. 숙제는 다 해?") == ("숙제는 다 해?", 0)
assert T.cut("보리야. 사과.", "모리야. 어? 사과.")[0] == ""  # 확정하면서 고친 것은 남은 글이 아니다
assert T.cut("숙제는 다 해? 아, 네.", "아, 네.")[0] == "" and T.cut("네.", "")[0] == ""
interim, final = (lambda k: lambda t: {"serverContent": {k: {"text": t}}})("interimInputTranscription"), (lambda k: lambda t: {"serverContent": {k: {"text": t}}})("inputTranscription")
begin, stop = ({"voiceActivity": {"type": f"ACTIVITY_{x}", "audioOffset": "1s"}} for x in ("START", "END"))
def read(*said): r = T.Reader(); return [t for m in said for t in r.read(m)], r.end()
assert read(begin, interim("네."), final("네."), stop) == (["네."], [])
assert read(begin, interim("네. 잘 돼?"), final("네."), stop) == (["네."], ["잘 돼?"])  # 미뤄진 글은 연결이 바뀔 때만 낸다
assert read(begin, interim("네. 잘 돼?"), final("네."), stop, begin, interim("응."), final("잘 돼? 응."), stop) == (["네.", "잘 돼? 응."], [])
assert read(begin, interim("누구세요?"), stop, begin, interim("저요."), final("저요."), stop) == (["누구세요?", "저요."], [])  # 확정 글이 오지 않은 말
assert read(begin, interim("누구세요?"), stop, begin, interim("저요."), final("누구세요? 저요."), stop) == (["누구세요?", "저요."], [])  # 늦게 온 것은 두 번 내지 않는다

class Fake(socket.socket):  # 아직 안 온 것을 암호화 소켓처럼 알린다
    def recv(self, n):
        try: return super().recv(n)
        except BlockingIOError: raise ssl.SSLWantReadError from None

a, b = socket.socketpair(); tail = lambda t: {"serverContent": {"interimInputTranscription": {"text": t}}}  # noqa: E731
long = "우리 동네에는 한때 서로 몰랐던 이웃들이 함께 모여 있습니다. 많은 사람이 이 골목에 봄이 왔다고 말할 겁니다."
assert read(tail(long + " 그런데"), tail(long + " 그런데 아직은 아닙니다"), tail(long + " 그런데 아직은 아닙니다"))[0] == [long]  # 쉬지 않는 말은 끝난 문장부터 낸다
assert read(*[tail(long + " 그런데 아직은 아닙니다")] * 2, {"serverContent": {"inputTranscription": {"text": long + " 그런데 아직은 아닙니다."}}})[0] == [long, "그런데 아직은 아닙니다."]
assert read(tail("짧은 말. 그리고 이어지는 말"), tail("짧은 말. 그리고 이어지는 말"))[0] == []  # 짧으면 확정 글을 기다린다
assert T.fresh("The bus never came here.", "came here. Here is a") == "Here is a" and T.fresh("네.", "네. 맞아요") == "네. 맞아요"
r = T.Reader(); r.read(tail("하나")); r.read(tail("목록:\n * 지어낸 글")); assert r.shown == "하나"
fixed = lambda t: {"serverContent": {"inputTranscription": {"text": t}}}  # noqa: E731
both = "우리 동네에는 한때 서로 몰랐던 이웃들이 함께 모여 있습니다. 많은 사람이 봄이 왔다고 말할 겁니다."  # 일찍 낸 두 문장이 확정 글 둘로 나뉘어 오면 두 번 내지 않는다
assert read(*[tail(both + " 그런데 아직은")] * 2, fixed(both.split(". ")[0] + "."), fixed(both.split(". ")[1] + " 그런데 아직은 아닙니다."))[0] == [both, "그런데 아직은 아닙니다."]
line = T.Line.__new__(T.Line); line.sock = Fake(fileno=a.detach()); line.got = line.part = b""
frame = lambda first, d: bytes([first]) + (bytes([len(d)]) if len(d) < 126 else b"\x7e" + len(d).to_bytes(2, "big")) + d
d = json.dumps({"x": "가" * 100}).encode()
b.sendall(frame(1, d[:50]) + frame(0x89, b"hi") + frame(0x80, d[50:]) + frame(0x82, b'{"y":1}')[:4]); got = line.poll()
assert got == [{"x": "가" * 100}], got  # 나뉘어 온 글을 잇고, 그 사이에 낀 안부(ping)에 답한다
pong = b.recv(100); assert pong[0] == 0x8A and bytes(x ^ pong[2 + i % 4] for i, x in enumerate(pong[6:])) == b"hi"
b.sendall(frame(0x82, b'{"y":1}')[4:]); assert line.poll() == [{"y": 1}]  # 반만 온 것은 다음에 마저 읽는다
line._frame(1, "가나다".encode()); sent = b.recv(100); assert bytes(x ^ sent[2 + i % 4] for i, x in enumerate(sent[6:])).decode() == "가나다"
b.close()
try: line.poll(); raise SystemExit("끊긴 것을 모름")
except T.Closed: print("통과")
