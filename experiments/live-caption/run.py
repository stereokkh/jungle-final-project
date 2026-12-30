"""영상의 한 부분을 재생 속도로 흘려 넣고, 버퍼를 자른 뒤 캡션이 모두 나올 때까지 몇 초 걸리는지 잰다.

실행: python run.py 영상.mp4 --start 330 --seconds 45
"""

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from models import HERE, PEEK_PYTHON, PYTHON
from rules import Joiner

OUT = HERE / "out"


def cut_video(video, clip, start, seconds):
    """화면만 잘라 낸다. 소리는 원본에서 바로 읽는다."""
    import av

    part = clip.with_name("part-" + clip.name)
    with av.open(str(video)) as source, av.open(str(part), "w") as made:
        old = source.streams.video[0]
        new = made.add_stream("libx264", rate=old.average_rate)
        new.width, new.height, new.pix_fmt = old.width, old.height, "yuv420p"
        new.codec_context.time_base = old.time_base
        source.seek(int(start * av.time_base))
        first = last = None
        for frame in source.decode(old):
            if frame.time < start:
                continue
            if frame.time >= start + seconds:
                break
            if first is None:
                first = frame.pts
            last = frame.time
            frame.pts -= first
            frame.dts, frame.pict_type = None, 0
            made.mux(new.encode(frame))
        made.mux(new.encode(None))
    if last is None or last < start + seconds - 1:
        part.unlink()
        raise SystemExit("이 구간에는 화면이 빠진 곳이 있습니다. 다른 구간을 골라 주세요.")
    part.replace(clip)


class Run:
    def __init__(self, video, clip, start, seconds):
        env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1"}
        self.seconds, self.said, self.sentences = seconds, [], []
        self.lock, self.joiner = threading.Lock(), Joiner()
        self.texts, self.alike, self.order, self.heard, self.began = {}, {}, [], 0.0, 0.0
        self.workers = {}
        for role in ("speech", "voice", "text", "frame"):
            with open(OUT / f"error-{role}.txt", "w", encoding="utf-8") as errors:
                self.workers[role] = subprocess.Popen(
                    [PEEK_PYTHON if role == "frame" else PYTHON, "-W", "ignore", HERE / "worker.py", role, video, clip,
                     str(start), str(seconds)],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors, env=env, encoding="utf-8")

    def tell(self, role, **what):
        try:
            self.workers[role].stdin.write(json.dumps(what) + "\n")
            self.workers[role].stdin.flush()
        except OSError:
            pass  # 이미 멈춘 작업은 끝에서 알린다

    def listen(self, role, until):
        for line in self.workers[role].stdout:
            said = json.loads(line)
            if until in said:
                if role == "speech" and until == "done":
                    self.tell("voice", end=True)
                return
            if "cut" in said:
                self.tell("voice", **said)
            elif "border" in said:
                self.tell("frame", border=said["border"])
            self.join(said)
            if "heard" not in said and "cut" not in said:
                self.said.append({"role": role, **said})
        for name in ("voice", "frame") if role == "speech" else ():  # 기다리는 작업이 멈추지 않게 한다
            self.workers[name].kill()
        self.said.append({"role": role, "stopped": True})

    def join(self, said):
        """글과 목소리 비교가 둘 다 온 토막부터 차례로 문장을 잇는다."""
        with self.lock:
            if "heard" in said:
                self.heard = said["heard"]
            elif "text" in said:
                self.texts[said["a"], said["b"]] = said["text"]
                self.order.append((said["a"], said["b"]))
            elif "similarity" in said:
                self.alike[said["a"], said["b"]] = said["similarity"]
            else:
                return
            made = []
            while self.order and self.order[0] in self.alike:
                key = self.order.pop(0)
                made += self.joiner.quiet(key[0]) + self.joiner.add(*key, self.texts[key], self.alike[key])
            if not self.order:
                made += self.joiner.quiet(self.heard)
            self.sentences += [(*m, round(time.time() - self.began - m[1], 2)) for m in made]

    def together(self, until):
        threads = [threading.Thread(target=self.listen, args=(role, until)) for role in self.workers]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        if stopped := [s["role"] for s in self.said if "stopped" in s]:
            for worker in self.workers.values():
                worker.kill()
            raise SystemExit(f"멈춘 작업: {', '.join(stopped)}. out/error-작업.txt에 까닭이 있습니다.")

    def go(self):
        self.together("ready")
        self.began = time.time() + 0.2
        for role in self.workers:
            self.tell(role, start=self.began, total=self.seconds)
        self.together("done")
        self.sentences += [(*m, round(time.time() - self.began - m[1], 2)) for m in self.joiner.quiet(float("inf"))]


def delays(said, border):
    """버퍼를 자른 시각부터 그 버퍼의 결과가 다 나올 때까지. 음수면 자르기 전에 끝났다."""
    def last(key, when, upto):
        done = [s["at"] for s in said if key in s and s[when] <= upto]
        return round(max(done, default=0) - border, 2)

    borders = [s["border"] for s in said if "border" in s]
    sounds = [s["at"] for s in said if "sounds" in s]
    return {"말": last("text", "b", border + 0.2), "소리": round(sounds[borders.index(border)] - border, 2),
            "화자": last("similarity", "b", border + 0.2), "화면 글자": last("read", "read", border - 0.01),
            "프레임": round(next(s["at"] for s in said if s.get("picked") == border) - border, 2)}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("video", type=Path)
    p.add_argument("--start", type=float, default=0, help="영상의 몇 초부터")
    p.add_argument("--seconds", type=float, default=45, help="몇 초 동안")
    a = p.parse_args()
    video = a.video.resolve()
    if not video.is_file():
        p.error(f"영상이 없습니다: {video}")
    OUT.mkdir(exist_ok=True)
    name = f"{video.stem} {a.start:g}-{a.start + a.seconds:g}"
    clip = OUT / f"{name}.mp4"
    if not clip.exists():
        cut_video(video, clip, a.start, a.seconds)
    run = Run(video, clip, a.start, a.seconds)
    run.go()
    buffers, before = [], 0.0
    for s in [s for s in run.said if "border" in s]:
        took = delays(run.said, s["border"])
        buffers.append({"start": before, "end": s["border"], "talking": s["talking"], "delays": took})
        print(f"{before:5.1f}~{s['border']:5.1f}초{' (말 도중)' if s['talking'] else ''}: "
              f"자른 뒤 {max(0, *took.values()):.2f}초에 모두 끝 {took}")
        before = s["border"]
    print("\n문장 (끝난 뒤 나오기까지)")
    for start, end, text, late in run.sentences:
        print(f"{start:6.2f}~{end:6.2f}  {late:.1f}초  {text}")
    result = {"video": str(video), "start": a.start, "seconds": a.seconds, "buffers": buffers,
              "sentences": [dict(zip(("start", "end", "text", "delay"), s, strict=True)) for s in run.sentences],
              "speakers": [s["speakers"] for s in run.said if "speakers" in s][-1:],
              "texts": next(s["texts"] for s in run.said if "texts" in s),
              "frames": next(s["frames"] for s in run.said if "frames" in s)}
    (OUT / f"{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
