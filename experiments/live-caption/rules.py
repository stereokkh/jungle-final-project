"""끝나지 않은 문장을 잇는 규칙과 버퍼를 자르는 규칙. 모델 없이 시각과 글만 다룬다."""

import re

GAP = 1.5  # 이 안에 이어지는 말만 같은 문장으로 본다
LONGEST = 10.0  # 이은 문장이 이보다 길어지면 더 붙이지 않는다
SAME = 0.24  # audio-timeline/speakers.py의 기준과 같다
SHORTEST_BUFFER = 10.0  # PEEK이 한 번에 보는 길이와 같다
LONGEST_BUFFER = 15.0
END = re.compile(r"([.?!~]|다|요|죠|까|네|냐|니|자|라|지|어|아|야|봐|래|줘|걸|구나|거든|여|응|음)$")


class Joiner:
    """끝나지 않은 문장을 붙들고 있다가, 비슷한 목소리가 곧 이어지면 붙인다."""

    def __init__(self):
        self.held = None

    def add(self, start, end, text, similarity):
        """새 토막을 넣고, 이제 내보낼 문장들을 (시작, 끝, 글)로 받는다. similarity는 바로 앞 토막과 목소리가 비슷한 정도."""
        if not text:
            return []
        out, held, self.held = [], self.held, None
        if held:
            if (start - held[1] <= GAP and end - held[0] <= LONGEST
                    and similarity is not None and similarity >= SAME):
                start, text = held[0], f"{held[2]} {text}"
            else:
                out.append(held)
        if END.search(text):
            out.append((start, end, text))
        else:
            self.held = (start, end, text)
        return out

    def quiet(self, until):
        """until초까지 새 말이 없었다. 더 기다려도 붙을 것이 없으면 그대로 내보낸다."""
        if self.held and until - self.held[1] > GAP:
            held, self.held = self.held, None
            return [held]
        return []


class Cutter:
    """버퍼를 말이 쉬는 곳에서 자른다. 끝까지 쉬는 곳이 없으면 그냥 자르고, 걸친 말은 다음 버퍼로 넘어간다."""

    def __init__(self, shortest=SHORTEST_BUFFER, longest=LONGEST_BUFFER):
        self.at, self.shortest, self.longest = 0.0, shortest, longest

    def look(self, have, talking, last):
        """have초까지 들었을 때 자를 시각. 아직이면 None.

        talking은 지금 하는 말의 시작(없으면 None), last는 마지막으로 끝난 말 (시작, 끝, 글)이다.
        """
        if have - self.at < self.shortest:
            return None
        if have - self.at >= self.longest:
            self.at += self.longest
            return self.at
        unfinished = last and not END.search(last[2]) and have - last[1] <= GAP
        if talking is None and not unfinished:
            self.at = have
            return self.at
        return None
