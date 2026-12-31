"""다른 실험 폴더의 모델을 빌려 온다. 이 파일은 각 작업의 프로세스 안에서만 부른다."""

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXPERIMENTS = HERE.parent
AUDIO = EXPERIMENTS / "audio-timeline"
PYTHON = EXPERIMENTS / "live-narration" / "small" / "claude" / ".venv" / "Scripts" / "python.exe"
PEEK_PYTHON = EXPERIMENTS / "frame-select" / ".venv" / "Scripts" / "python.exe"
WEIGHTS = Path(os.environ.get("PEEK_WEIGHTS", Path.home() / "Downloads"))


def peek_folder():
    """peek-poc는 아직 자기 브랜치의 작업 폴더에만 있다."""
    here = EXPERIMENTS / "peek-poc"
    return here if here.exists() else EXPERIMENTS.parent / ".claude" / "worktrees" / "peek-poc" / "experiments" / "peek-poc"


def audio_timeline():
    sys.path.insert(0, str(AUDIO))
    import timeline

    return timeline


def korean_listener():
    """한국어 토막 하나를 글로 바꾸는 함수. 빠르게 하려고 단어 시각과 재시도를 뺐다."""
    timeline = audio_timeline()
    os.environ["PATH"] = f"{timeline.CUDA}{os.pathsep}{os.environ['PATH']}"
    from faster_whisper import WhisperModel

    device = os.environ.get("DEVICE", "cuda")  # 그래픽카드가 없는 컴퓨터는 vlm-input/start.py가 cpu로 바꿔 준다
    whisper = WhisperModel(str(timeline.KOREAN), device=device, compute_type="int8" if device == "cpu" else "int8_float16")

    def listen(clip):
        found, _ = whisper.transcribe(clip, language="ko", beam_size=5, temperature=0, without_timestamps=True,
                                      vad_filter=False, condition_on_previous_text=False)
        first = next(iter(found), None)  # 뒤에 나오는 것은 조용한 꼬리에서 지어낸 말이다
        return first.text.strip() if first else ""

    return listen
