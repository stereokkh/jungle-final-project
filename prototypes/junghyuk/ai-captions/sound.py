"""영상에서 소리만 꺼내 파일로 저장한다. 보내는 프로그램보다 먼저 켜고, 끝나면 꺼져서 램을 비운다.

python sound.py <영상> <영상이름.pcm>

소리 파일은 16kHz, 한 채널, 16비트이고 머리말이 없다. FFmpeg로 만들어도 된다: ffmpeg -i <영상> -vn -ac 1 -ar 16000 -f s16le <영상이름.pcm>
"""

import sys
from itertools import chain
from pathlib import Path

SR = 16000
HOLE = 0.1  # 소리의 시각이 이만큼(초) 넘게 뛰면 빈 곳으로 본다. 변환기 안에 남는 소리는 이보다 짧다
NO_SOUND, BAD_VIDEO = 3, 4  # 끝날 때 주는 번호. demo_captions.py가 보고 다시 할지 정한다
# 영상을 여는 순간에만 쓰는 목록이다. 없으면 화면도 한 장 풀어 보느라 h264 영상에서 6MB를 더 쓴다. 목록에 없는 소리도 꺼내진다
SOUND_ONLY = "aac,mp3,mp3float,opus,libopus,vorbis,flac,alac,ac3,eac3,pcm_s16le,pcm_s16be"


def save_sound(video: Path, out: Path) -> None:
    """영상의 소리를 조금씩 꺼내 파일에 쓴다."""
    import av

    with av.open(str(video), options={"codec_whitelist": SOUND_ONLY}) as f, out.open("wb") as file:
        if not f.streams.audio:
            raise ValueError("소리가 없는 영상입니다.")
        change, wrote, zero = av.AudioResampler(format="s16", layout="mono", rate=SR), 0, (f.start_time or 0) / av.time_base
        for frame in chain(f.decode(audio=0), [None]):  # None은 변환기에 남은 소리를 마저 꺼낸다
            if frame is not None and frame.time is not None and (gap := round((frame.time - zero) * SR) - wrote) > HOLE * SR:
                while gap > 0:  # 소리가 화면보다 늦게 시작하거나 중간에 비면 그만큼 조용한 소리로 채운다. 안 채우면 뒤의 자막이 모두 일찍 나온다
                    file.write(bytes(min(gap, SR) * 2))
                    wrote, gap = wrote + min(gap, SR), gap - SR
            for part in change.resample(frame):
                file.write(bytes(part.planes[0])[: part.samples * 2])
                wrote += part.samples


if __name__ == "__main__":
    import av

    try:
        save_sound(Path(sys.argv[1]), Path(sys.argv[2]))
    except (av.FFmpegError, ValueError) as e:  # 깨진 영상의 오류는 둘 다에 든다
        print(e, file=sys.stderr)
        sys.exit(1 if isinstance(e, OSError) else BAD_VIDEO if isinstance(e, av.FFmpegError) else NO_SOUND)
