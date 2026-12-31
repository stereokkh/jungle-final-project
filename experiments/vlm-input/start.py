"""대시보드를 설치하고 켠다. 처음에는 필요한 것을 모두 받고, 다음부터는 바로 켠다. 자세한 안내는 INSTALL.md에 있다.

사용법: 파이썬 3.13으로 python start.py [--port 8840] [--cpu] [--no-browser]   →  http://localhost:8840
"""

import argparse
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import threading
import time
import venv
import webbrowser
from pathlib import Path
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent
VENV = HERE / ".venv"
LISTS = EXPERIMENTS.parent / "infra" / "narration" / "models.txt", HERE / "models.txt"  # 지문, 둘 곳, 받을 곳
NEEDS = [HERE / f"requirements-{x}.txt" for x in ("look", "listen")]
SPEAKERS = "sherpa-onnx==2.0.4"  # infra/narration/Dockerfile과 같은 버전
TORCH = "torch==2.8.0", "torchvision==0.23.0"
BIG = 4000  # MB. 그래픽 메모리가 이보다 작으면 받아쓰기에 작은 모델을 쓴다
DOCKER = os.environ.get("IN_DOCKER") == "1"  # 도커는 이미지를 만들 때 설치를 마친다


def card():
    """NVIDIA 그래픽카드의 (메모리 MB, 세대). 없으면 None."""
    try:
        got = subprocess.run(["nvidia-smi", "--query-gpu=memory.total,compute_cap", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=20, check=True).stdout
        size, made = got.splitlines()[0].split(",")
        return float(size), float(made)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def python():
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def install(gpu):
    """이 폴더의 .venv에 파이썬 패키지를 설치한다. 목록이 그대로면 건너뛴다."""
    if sys.version_info[:2] != (3, 13):
        raise SystemExit(f"파이썬 3.13이 필요합니다. 지금은 {sys.version.split()[0]}입니다.\nhttps://www.python.org/downloads/ 에서 3.13을 받은 뒤 py -3.13 start.py (맥·리눅스는 python3.13 start.py)로 켜 주세요.")
    if sys.maxsize < 2**32:
        raise SystemExit("64비트 파이썬이 필요합니다.")
    kind = "cpu" if not gpu else "cu128" if gpu[1] >= 12 else "cu126"  # 50번대 그래픽카드는 cu128부터 된다
    want = hashlib.sha256("\n".join([kind, *TORCH, SPEAKERS, *(f.read_text(encoding="utf-8") for f in NEEDS)]).encode()).hexdigest()
    done = VENV / "installed.txt"
    if done.is_file() and done.read_text() == want:
        return
    need = 9 if gpu else 5
    if (left := shutil.disk_usage(HERE).free / 1e9) < need:
        raise SystemExit(f"디스크에 {need}GB가 비어 있어야 합니다. 지금은 {left:.1f}GB입니다.")
    print(f"처음 설치합니다. {'NVIDIA 그래픽카드를 씁니다.' if gpu else '그래픽카드 없이 CPU로 설치합니다.'} 인터넷 속도에 따라 5~30분 걸립니다.", flush=True)
    if not python().is_file() or subprocess.run([str(python()), "-m", "pip", "--version"], capture_output=True).returncode:
        venv.create(VENV, with_pip=True, clear=True)  # 만들다 끊긴 것이면 새로 만든다
    pip = [str(python()), "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location"]
    # 판(+cpu, +cu126)까지 적어야 나중에 그래픽카드를 달았을 때 바꿔 설치한다
    torch = [*TORCH] if sys.platform == "darwin" else [*(f"{x}+{kind}" for x in TORCH), "--index-url", f"https://download.pytorch.org/whl/{kind}"]
    for more in (torch, [*(x for f in NEEDS for x in ("-r", str(f))), SPEAKERS]):
        if subprocess.run([*pip, *more]).returncode:
            raise SystemExit("설치하지 못했습니다. 위 오류를 확인한 뒤 다시 실행하면 이어서 합니다.")
    done.write_text(want)


def fetch(want, file, url):
    """받은 파일이 적힌 값(sha256)과 같을 때만 제자리에 둔다."""
    file.parent.mkdir(parents=True, exist_ok=True)
    part = file.with_name(file.name + ".part")
    for left in (2, 1, 0):
        try:
            seen, had, told = hashlib.sha256(), 0, 0.0
            with urlopen(url, timeout=60) as got, part.open("wb") as out:
                total = int(got.headers.get("Content-Length") or 0)
                while piece := got.read(1 << 20):
                    seen.update(piece)
                    out.write(piece)
                    had += len(piece)
                    if time.monotonic() - told > 5 and total > 1 << 25:
                        told = time.monotonic()
                        print(f"  {had / 1e6:.0f}/{total / 1e6:.0f}MB", flush=True)
            if seen.hexdigest() == want:
                part.replace(file)
                return
            why = "받은 내용이 다릅니다"
        except OSError as wrong:
            why = wrong
        if left:
            print(f"  다시 받습니다: {why}", flush=True)
            time.sleep(3)
    part.unlink(missing_ok=True)
    raise SystemExit(f"모델을 받지 못했습니다: {file.name} ({why})\n인터넷을 확인하고 다시 실행하면 이어서 받습니다.")


def models(skip):
    """없는 모델만 받는다. skip은 쓰지 않을 받아쓰기 모델의 폴더 이름이다."""
    for one in LISTS:
        for line in one.read_text(encoding="utf-8").splitlines():
            want, name, url = line.split()
            file = EXPERIMENTS / name
            if file.is_file() or file.parent.name == skip:
                continue
            print(f"모델 받기: {name}", flush=True)
            fetch(want, file, url)


def usable():
    """이 torch로 그래픽카드 계산이 정말 되나. 드라이버가 낡았거나 torch가 모르는 세대이면 안 된다."""
    return not subprocess.run([sys.executable, "-W", "ignore", "-c", "import torch; (torch.ones(1, device='cuda') + 1).item()"], capture_output=True).returncode


def settle(gpu):
    """분석 프로그램들이 물려받을 환경변수를 정한다."""
    speech = EXPERIMENTS / "audio-timeline" / ".cache" / "models"
    big = speech / "whisper-large-v3-turbo"
    libs = Path(importlib.util.find_spec("torch").origin).parent / "lib"
    os.environ.setdefault("KOREAN_MODEL", str(big if gpu and gpu[0] >= BIG and (big / "model.bin").is_file() else speech / "whisper-small"))
    os.environ |= {"DEVICE": "cuda" if gpu else "cpu", "PYTHONUTF8": "1", "YOLO_OFFLINE": "true", "HF_HUB_OFFLINE": "1"}
    if gpu and os.name == "nt":  # 받아쓰기는 torch와 함께 설치된 CUDA 파일을 빌려 쓴다
        os.environ["CUDA_DLLS"] = str(libs)
    elif gpu:
        nvidia = libs.parent.parent / "nvidia"
        os.environ["LD_LIBRARY_PATH"] = os.pathsep.join([str(nvidia / x / "lib") for x in ("cublas", "cudnn")] + [os.environ.get("LD_LIBRARY_PATH", "")])
    print(f"{'NVIDIA 그래픽카드' if gpu else 'CPU'}로 분석합니다. 받아쓰기 모델: {Path(os.environ['KOREAN_MODEL']).name}", flush=True)
    if not gpu:
        print("CPU로는 느려서 화면을 덜 자주 살핍니다. 화면을 공유할 때 다른 무거운 프로그램은 꺼 두세요.", flush=True)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--port", type=int, default=8840)
    ask.add_argument("--cpu", action="store_true", help="그래픽카드가 있어도 CPU로 돌린다")
    ask.add_argument("--no-browser", action="store_true", help="브라우저를 열지 않는다")
    ask.add_argument("--only-models", choices=("small", "all"), help=argparse.SUPPRESS)  # 도커 이미지를 만들 때 쓴다
    ask = ask.parse_args()
    if ask.only_models:
        return models("whisper-large-v3-turbo" if ask.only_models == "small" else None)
    if DOCKER and os.getuid() == 0 and (own := os.stat(os.environ["DATA"])).st_uid:  # 결과를 이 폴더의 주인 것으로 남긴다
        os.setgroups([])
        os.setgid(own.st_gid)
        os.setuid(own.st_uid)
    gpu = None if ask.cpu or os.environ.get("DEVICE") == "cpu" else card()
    if not DOCKER and Path(sys.prefix).resolve() != VENV:
        install(gpu)
        try:
            raise SystemExit(subprocess.run([str(python()), "-X", "utf8", str(HERE / "start.py"), *sys.argv[1:]]).returncode)
        except KeyboardInterrupt:  # Ctrl+C는 아래 프로그램도 함께 받아 스스로 정리한다
            raise SystemExit(0) from None
    if gpu and not usable():
        print("그래픽카드를 쓸 수 없어 CPU로 켭니다. 그래픽카드 드라이버를 새로 설치하면 나아질 수 있습니다.", flush=True)
        gpu = None
    if not DOCKER:
        models("whisper-small" if gpu and gpu[0] >= BIG else "whisper-large-v3-turbo")
    settle(gpu)
    if not DOCKER and not ask.no_browser:
        late = threading.Timer(2.0, webbrowser.open, [f"http://localhost:{ask.port}"])
        late.daemon = True
        late.start()
    import server

    sys.argv = ["server.py", "--port", str(ask.port), *(["--host", "0.0.0.0"] if DOCKER else [])]
    server.serve()


if __name__ == "__main__":
    main()
