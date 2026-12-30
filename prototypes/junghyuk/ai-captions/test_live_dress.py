"""live_dress.py 시험. 구글에 보내지 않는다."""
import json, sys; sys.dont_write_bytecode = True
import live_dress as L

assert L.parts("괜찮을 겁니다. I think we are fine. 다음 소식입니다.") == [(False, "괜찮을 겁니다."), (True, "I think we are fine."), (False, "다음 소식입니다.")]
assert L.parts("VR 테스트를 iPhone 17 Pro로 합니다.") == [(False, "VR 테스트를 iPhone 17 Pro로 합니다.")]
assert L.parts("Oh my!") == [(True, "Oh my!")] and L.parts("200") == [(False, "200")] and L.parts("これは何ですか") == [(True, "これは何ですか")]
L.ON.clear(); L.ON.add("translate"); out = []
answer = lambda t: {"steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps(t, ensure_ascii=False)}]}]}
d = L.Dress(out.append, lambda body: answer({"language": "영어", "korean": "괜찮을 겁니다."}))
d.show({"at": 1.0, "text": "임시", "final": False}); d.show({"at": 2.0, "text": "안녕하세요. I think we are fine.", "final": True}); assert d.close()["asked"] == 1
assert out[0] == {"at": 1.0, "text": "임시", "final": False} and [r["id"] for r in out[1:]] == [1, 2, 2] and out[1]["text"] == "안녕하세요."
assert out[2]["text"] == "I think we are fine." and out[3]["text"] == "괜찮을 겁니다." and out[3]["original"] == "I think we are fine.", out
bad = []; d = L.Dress(bad.append, lambda body: 1 / 0); d.show({"at": 2.0, "text": "I think we are fine.", "final": True}); assert d.close()["failed"] == 1 and len(bad) == 1  # 실패하면 원래 글
L.PER_MINUTE = 0; d = L.Dress(bad.append, lambda body: 1 / 0); d.show({"at": 2.0, "text": "I think we are fine.", "final": True}); assert d.close()["skipped"] == 1
L.ON.clear(); L.ON.add("song"); out = []; d = L.Dress(out.append, lambda body: 1); d.model = None
sing, talk = {"sing": 0.6, "talk": 0.1, "music": 0.9}, {"sing": 0.0, "talk": 0.9, "music": 0.1}
for i in range(80):
    d.hear(i / 2, sing if i < 60 else talk)
    if i in (10, 24, 76): d.show({"at": i / 2, "text": f"줄{i}", "final": True})
d.close(); assert [(r["id"], r.get("song", False)) for r in out] == [(1, False), (1, True), (2, True), (3, False)], out
print("통과")
