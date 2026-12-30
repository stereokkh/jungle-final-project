"""live_who.py 시험. 구글에 보내지 않는다."""
import sys, time; sys.dont_write_bytecode = True
import live_who as L

w = lambda a, t, s: {"startMs": a, "endMs": a + 300, "text": t, "speaker": s}
heard = [w(0, "안녕.", "x"), w(1000, "이거", "y"), w(1300, "먹어?", "y"), w(2000, "응.", "x"), w(2500, "좋아.", "x")]
before, parts = L.split("이거 먹어? 응. 좋아.", heard)
assert before == "x" and [(p["text"], p["who"], p["a"]) for p in parts] == [("이거 먹어?", "y", 1000), ("응. 좋아.", "x", 2000)], parts
assert len(L.split("이거 먹어 응.", heard)[1]) == 1  # 말이 끝나지 않은 자리에서는 나누지 않는다
assert [x["text"] for x in L.split("음음. 이거 먹어? 응.", heard)[1]] == ["음음. 이거 먹어?", "응."]  # 맞추지 못한 첫 낱말은 뒤에 붙인다
assert L.split("전혀 다른 글자입니다", heard) is None and L.split("", heard) is None and L.split("안녕.", [])  is None and L.split("안녕.", heard)[0] is None
back = lambda see, **v: {"see": {"noul": see}, "voice": {"probabilities": v}}
assert L.called(back(.9, man=1.0)) is None and L.called(back(.1, man=.9, woman=.1)) == "남자" and L.called(back(.1, man=.5, woman=.5)) == "목소리" and L.called(back(.1, machine=.6, woman=.4)) == "기계음"
L.SOON = L.SLOW = 0; out = []; L.Q._clip = lambda *a: {}
def change(row, new): row.update(new); out.append(dict(row))
see = lambda body: back(.1, woman=1.0) if "응" in body["input"][0]["text"] else back(.9, man=1.0)
v = L.Voices(change, lambda at: b"", lambda pcm: heard, see); v.sound(b"\0" * 96000)
a, b = {"id": 1, "text": "이거 먹어? 응. 좋아."}, {"id": 2, "text": "못 찾는 글자들입니다"}
v.add(a, False, 0); v.add(b, False, 0); time.sleep(.3); tell = v.close()
assert a["turn"] and a["text"] == "이거 먹어?" and a["more"] == [{"text": "응. 좋아.", "turn": True, "speaker": "여자"}] and "speaker" not in a and b == {"id": 2, "text": "못 찾는 글자들입니다"}, (a, b)
assert tell["turned"] == 2 and tell["labeled"] == 1 and tell["failed"] == 0, tell
said = [w(0, "맛있네요.", "x"), w(1000, "네.", "y"), w(1500, "제주도", "x"), w(1800, "사람들은", "x")]
v = L.Voices(change, None, lambda pcm: said, see); one, two = {"id": 4, "text": "맛있네요."}, {"id": 5, "text": "제주도 사람들은"}
v.add(one, False, 0); v.add(two, False, 1); time.sleep(.3); v.close(); assert "turn" not in two, two  # 화면에 안 나온 "네."는 보지 않는다
v = L.Voices(change, None, lambda pcm: 1 / 0, see); c = {"id": 3, "text": "이거 먹어?"}; v.add(c, False, 0); time.sleep(.2); assert v.close()["failed"] == 1 and len(c) == 2  # 실패하면 글만 남는다
print("통과")
