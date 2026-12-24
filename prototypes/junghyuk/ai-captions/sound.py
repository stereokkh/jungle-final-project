"""영상에서 소리만 꺼내 파일로 저장한다. 보내는 프로그램보다 먼저 켜고, 끝나면 꺼져서 램을 비운다.

python sound.py <영상> <영상이름.pcm>

소리 파일은 16kHz, 한 채널, 16비트이고 머리말이 없다. FFmpeg로 만들어도 된다: ffmpeg -i <영상> -vn -ac 1 -ar 16000 -f s16le <영상이름.pcm>
"""

import sys
from itertools import chain
from pathlib import Path

SR = 16000
# 영상을 여는 순간에만 쓰는 목록이다. 없으면 화면도 한 장 풀어 보느라 h264 영상에서 6MB를 더 쓴다. 목록에 없는 소리도 꺼내진다
SOUND_ONLY = "aac,mp3,mp3float,opus,libopus,vorbis,flac,alac,ac3,eac3,pcm_s16le,pcm_s16be"


def save_sound(video: Path, out: Path) -> None:
    """영상의 소리를 조금씩 꺼내 파일에 쓴다."""
    import av

    with av.open(str(video), options={"codec_whitelist": SOUND_ONLY}) as f, out.open("wb") as file:
        if not f.streams.audio:
            raise ValueError("소리가 없는 영상입니다.")
        change = av.AudioResampler(format="s16", layout="mono", rate=SR)
        for frame in chain(f.decode(audio=0), [None]):  # None은 변환기에 남은 소리를 마저 꺼낸다
            for part in change.resample(frame):
                file.write(bytes(part.planes[0])[: part.samples * 2])


if __name__ == "__main__":
    save_sound(Path(sys.argv[1]), Path(sys.argv[2]))
