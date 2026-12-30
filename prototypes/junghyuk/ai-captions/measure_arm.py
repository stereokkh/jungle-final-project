"""ARM 리눅스에서 소리 꺼내기와 얌넷의 시간과 램을 잰다. 구글에는 아무것도 보내지 않는다.

python measure_arm.py    영상 대신 만든 잡음을 쓴다. 조용한 곳이 없어 얌넷이 모든 창을 듣는, 가장 오래 걸리는 경우다.

단계마다 프로그램을 따로 켜서 재므로 램은 그 단계 하나의 최댓값이다. 구글의 답을 기다리는 시간과 서버 프로그램의 램은 들어 있지 않다.
"""

import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).parent
MINUTES, TURNS = 10, 3  # 만든 소리의 길이(분), 같은 것을 재는 횟수


def make_sound(out: Path) -> None:
    """늘 같은 잡음. 세기가 천천히 오르내린다."""
    import numpy as np

    count = MINUTES * 60 * 16000
    loud = 0.12 + 0.08 * np.sin(np.arange(count) / 16000)
    out.write_bytes((np.random.default_rng(1).standard_normal(count) * loud * 32767).clip(-32768, 32767).astype("<i2").tobytes())


def make_video(pcm: Path, out: Path) -> None:
    """그 소리에 작은 h264 화면을 붙인 mp4"""
    from fractions import Fraction

    import av
    import numpy as np

    wav = np.frombuffer(pcm.read_bytes(), "<i2")
    with av.open(str(out), "w") as f:
        picture, sound = f.add_stream("libx264", rate=10), f.add_stream("aac", rate=48000, layout="stereo")
        size = picture.codec_context
        size.width, size.height, size.pix_fmt = 640, 360, "yuv420p"
        change = av.AudioResampler(format="fltp", layout="stereo", rate=48000)
        for second in range(MINUTES * 60):
            for i in range(10):
                f.mux(picture.encode(av.VideoFrame.from_ndarray(np.full((360, 640, 3), (second * 10 + i) % 255, np.uint8), format="rgb24")))
            part = av.AudioFrame.from_ndarray(wav[second * 16000 : (second + 1) * 16000].reshape(1, -1), format="s16", layout="mono")
            part.sample_rate, part.pts, part.time_base = 16000, second * 16000, Fraction(1, 16000)
            for frame in change.resample(part):
                f.mux(sound.encode(frame))
        for stream in (picture, sound):
            f.mux(stream.encode())


def one_window(pcm: Path) -> None:
    """라이브처럼 창 하나씩 들을 때의 시간(ms)"""
    import yamnet as Y

    start = time.perf_counter()
    model = Y.load()
    opened, data, took = time.perf_counter() - start, pcm.read_bytes(), []
    for i in range(400):
        part = data[i * Y.C.HOP * 2 : (i * Y.C.HOP + Y.C.WIN) * 2]
        start = time.perf_counter()
        Y.window(model, part)
        took.append((time.perf_counter() - start) * 1000)
    took = sorted(took[10:])  # 처음 몇 번은 준비하느라 느리다
    print(json.dumps({"open": opened * 1000, "middle": statistics.median(took), "slow": took[int(len(took) * 0.95)]}))


def all_sounds(pcm: Path) -> None:
    """처음 자막 뒤에 켜는 ATST-F가 그 소리를 모두 듣는다"""
    import sure_sfx as S

    S.listen(pcm)


def run(cpus: int, *words: object) -> tuple[float, float, str]:
    """프로그램 하나를 CPU cpus개로 돌린다: (걸린 초, 가장 많이 쓴 램 MB, 낸 글)"""
    env = os.environ | {"PYTHON_CPU_COUNT": str(cpus)}  # yamnet.py가 나눌 갈래 수를 이것으로 정한다
    cores = ",".join(map(str, sorted(os.sched_getaffinity(0))[:cpus]))
    with tempfile.TemporaryFile() as out:
        start = time.perf_counter()
        p = subprocess.Popen(["taskset", "-c", cores, sys.executable, *map(str, words)], stdout=out, env=env, cwd=HERE)
        _, status, used = os.wait4(p.pid, 0)
        took = time.perf_counter() - start
        p.returncode = os.waitstatus_to_exitcode(status)
        if p.returncode:
            raise SystemExit(f"{words}가 {p.returncode}번으로 멈췄다")
        out.seek(0)
        return took, used.ru_maxrss / 1024, out.read().decode()


def main() -> None:
    folder = Path(tempfile.mkdtemp())
    pcm, video, back = folder / "a.pcm", folder / "a.mp4", folder / "b.pcm"
    me, all_cpus = Path(__file__).name, len(os.sched_getaffinity(0))
    run(all_cpus, me, "--sound", pcm)
    run(all_cpus, me, "--video", pcm, video)
    cpu = subprocess.run(["lscpu"], capture_output=True, text=True, env=os.environ | {"LC_ALL": "C"}).stdout
    name = next((x.split(":", 1)[1].strip() for x in cpu.splitlines() if x.startswith("Model name")), "모름")
    say = [f"## {platform.machine()} · {name} · CPU {all_cpus}개", "", f"만든 소리 {MINUTES}분, {TURNS}번씩 재서 시간은 가운데값, 램은 가장 큰 값이다.", "", "| 하는 일 | CPU | 시간 | 램 |", "|---|---|---|---|"]
    for cpus in (2, 1):
        for what, words in (("빈 파이썬", ("-c", "pass")), ("소리 꺼내기", ("sound.py", video, back)), ("얌넷 전체 듣기", ("yamnet.py", pcm))):
            got = [run(cpus, *words) for _ in range(TURNS)]
            say.append(f"| {what} | {cpus}개 | {statistics.median(g[0] for g in got):.2f}초 | {max(g[1] for g in got):.0f}MB |")
        live = [run(cpus, me, "--window", pcm) for _ in range(TURNS)]
        w = [json.loads(g[2]) for g in live]
        say.append(f"| 라이브: 창 하나 | {cpus}개 | 보통 {statistics.median(x['middle'] for x in w):.1f}ms, 느릴 때 {max(x['slow'] for x in w):.1f}ms, 모델 열기 {statistics.median(x['open'] for x in w):.0f}ms | {max(g[1] for g in live):.0f}MB |")
    import sure_sfx as S

    if S.MODEL.exists():  # 오래 걸려서 한 번만 잰다. 갈래를 나누지 않아 CPU가 늘어도 빨라지지 않는다
        took, ram, _ = run(1, me, "--all", pcm)
        say.append(f"| ATST-F 전체 듣기 (1번) | 1개 | {took:.0f}초 | {ram:.0f}MB |")
    scores = json.loads(run(2, "yamnet.py", pcm)[2])
    say += ["", "점수 평균(다른 CPU와 견주는 값): " + ", ".join(f"{g} {statistics.mean(x for x in row if x is not None):.4f}" for g, row in sorted(scores.items()))]
    print("\n".join(say))
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(path).write_text("\n".join(say) + "\n", encoding="utf-8")


if __name__ == "__main__":
    jobs = {"--sound": make_sound, "--video": make_video, "--window": one_window, "--all": all_sounds}
    if len(sys.argv) > 1:
        jobs[sys.argv[1]](*map(Path, sys.argv[2:]))
    else:
        main()
