"""줄 끊기 시험. 만든 소리와 낱말만 쓴다. python test_line_breaks.py"""

import sys

sys.dont_write_bytecode = True
import line_breaks as B
import transcribe as W

assert "numpy" not in sys.modules

say = lambda text, a, b, stop=None, who="1": {"text": text, "startMs": a, "endMs": b, "speaker": who} | ({} if stop is None else {"stopMs": stop})  # noqa: E731

# 소리가 그친 때: 구글은 첫 단어가 2초까지라고 적었지만 소리는 1초에 그친다. 배경음악(100)이 있어도 찾는다
for quiet in (0, 100**2):
    loud = [3000**2] * 50 + [quiet] * 50 + [3000**2] * 50
    got = B.find_stops(loud, [say("첫말", 0, 2000), say("다음", 2000, 3000)])
    assert abs(got[0]["stopMs"] - 1000) <= 40 and got[1]["stopMs"] == 3000 and got[0]["endMs"] == 2000, got
steady = B.find_stops([3000**2] * 150, [say("첫말", 0, 2000), say("다음", 2000, 3000)])
assert steady[0]["stopMs"] == 2000  # 쉬지 않았으면 적힌 끝 그대로
short = B.find_stops([3000**2] * 50 + [0] * 5 + [3000**2] * 95, [say("첫말", 0, 2000), say("다음", 2000, 3000)])
assert short[0]["stopMs"] == 2000  # 0.1초는 쉰 것이 아니다
assert B.find_stops([], []) == [] and B.find_stops([1.0], [say("응", 0, 20)])[0]["stopMs"] == 20

for a, b, want in (("할", "수", -1), ("먹지", "않았다", -1), ("좋은", "사람", -1), ("가족의", "중심을", -1), ("떼고", "정전", 1), ("없어서", "먼저", 1), ("1차,", "2차", 1), ("100만", "원", -1), ("한국은행은", "서울에", 0.3), ("항아리가", "유리잖아요.", -1), ("항아리가", "유리", 0), ("떼고", "갔다.", 1), ("홍길동", "씨", -1), ("홍길동", "씨를", -1), ("하루", "님도", -1), ("하루", "님,", -1), ("노란", "씨앗을", -1), ("작은아버지", "씨앗을", 0), ("어제", "씨름을", 0)):
    assert B.fit(a, b) == want, (a, b, B.fit(a, b))


def lines(text, rest=()):
    """0.2초마다 한 낱말. rest에 적힌 낱말 뒤에서는 그만큼 소리가 먼저 그친다"""
    return [t for *_, t in W.to_lines([say(t, i * 300, i * 300 + 300, i * 300 + 300 - dict(rest).get(t, 0)) for i, t in enumerate(text.split())])]


long = "새벽에 낡은 스티커를 떼고 정전 사태로 집에 있는 시간이 늘어나면서 독서가 더 늘어 이제는 뛰어다닌다"
got = lines(long)
assert " ".join(got) == long and all(B.wide(t) <= B.WIDEST for t in got) and got[0].endswith(("떼고", "늘어나면서", "사태로")), got
assert lines("짧은 문장은 그대로 둔다") == ["짧은 문장은 그대로 둔다"]
# 1초 넘게 쉬면 짧은 문장도 끊는다. 붙는 말 사이에서는 쉬어도 잇는다
far = lambda a, b: [t for *_, t in W.to_lines([say(a, 0, 2000, 500), say(b, 2000, 2400, 2400)])]  # noqa: E731
assert far("그런데", "저기") == ["그런데", "저기"] and far("할", "수") == ["할 수"]
rest = lambda ms: len(W.to_lines([say("그런데", 0, 2000, 2000 - ms), say("저기", 2000, 2400, 2400)]))  # noqa: E731
assert rest(900) == 1 and rest(1000) == 2
# 붙는 말뿐이라 길이를 지킬 수 없으면 어쩔 수 없이 끊고, 글은 잃지 않는다
tight = " ".join(["아름다운"] * 20)
assert " ".join(lines(tight)) == tight and len(lines(tight)) > 1
# 줄이 뜬 시간은 stopMs가 아니라 지금처럼 정한다
assert W.to_lines([say("전화", 0, 2000, 1500), say("좀", 2000, 5900, 2100)]) == [(0, 2650, "전화 좀")]
# 길이가 0인 낱말도 잃지 않는다
assert W.to_lines([say("어", 100, 100, 100)]) == [(100, 1100, "어")]
# 글자마다의 때: 0.8초짜리 네 글자는 0.2초마다 나온다. 끝이 18초로 늘어나 와도 말한 만큼(0.5 + 0.15 × 4초)만 쓴다
assert B.letters(say("안녕하세", 1000, 3000, 1800)) == [1000, 1200, 1400, 1600]
assert B.letters(say("그런가?", 0, 18200)) == [0, 275, 550, 825] and B.letters(say("응", 5, 5)) == [5]
# 화면의 단어마다 시각을 붙인다. 구글이 나눈 단어와 띄어쓰기가 달라도 글자로 맞추고, 줄 밖으로 나가지 않는다
got = B.timed([(0, 900, "가나다 라"), (1000, 1100, "마")], [say("가나", 0, 400), say("다", 400, 600), say("라", 600, 1000), say("마", 1000, 2000)])
assert got[0][0] == {"text": "가나다", "startMs": 0, "endMs": 600} and got[0][1]["startMs"] == 600 and got[0][1]["endMs"] <= 900, got
assert got[1] == [{"text": "마", "startMs": 1000, "endMs": 1100}], got

print("모두 통과")
