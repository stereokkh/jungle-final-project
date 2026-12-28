"""변환된 영상에 소리2(원본에 해설을 합친 것)를 더해요.

모양은 docs/interfaces/streaming.md(I5)를 따라요.
python -m src.modules.description.add_sound <영상 폴더> <소리2 파일> <해설 version>
영상 폴더는 S3의 hls/{video_id}/를 내 컴퓨터에 받은 것이에요. S3에는 올리지 않아요.
ffmpeg가 필요해요.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path


def attributes(line: str) -> dict[str, str]:
    return dict(re.findall(r'([A-Z0-9-]+)=("[^"]*"|[^,]*)', line))


def original(master: str) -> tuple[str, dict[str, str]]:
    """목록에서 소리1의 줄을 찾아요."""
    for line in master.splitlines():
        if line.startswith("#EXT-X-MEDIA:"):
            values = attributes(line)
            if values["TYPE"] == "AUDIO" and values["NAME"] == '"original"':
                return line, values
    raise ValueError("소리1(original)이 없어요. 화면과 소리를 먼저 나눠야 해요.")


def add_line(master: str, version: int) -> str:
    """소리1 바로 아래에 소리2를 적어요. 예전 소리2가 있으면 바꿔요."""
    line, values = original(master)
    values |= {
        "NAME": '"description"',
        "DEFAULT": "NO",
        "AUTOSELECT": "NO",  # 시청자가 해설을 켤 때만 틀어요.
        "CHARACTERISTICS": '"public.accessibility.describes-video"',
        "URI": f'"description/{version}/index.m3u8"',
    }
    added = "#EXT-X-MEDIA:" + ",".join(f"{k}={v}" for k, v in values.items())
    kept = [x for x in master.splitlines() if 'NAME="description"' not in x]
    kept.insert(kept.index(line) + 1, added)
    return "\n".join(kept) + "\n"


def ffmpeg(*args: str | Path) -> str:
    done = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-y", *map(str, args)],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if done.returncode:
        raise RuntimeError(done.stderr[-1000:])
    return done.stderr


def seconds(playlist: Path) -> float:
    return sum(map(float, re.findall(r"#EXTINF:([\d.]+)", playlist.read_text("utf-8"))))


def add_sound(folder: Path, sound: Path, version: int) -> None:
    index = folder / "index.m3u8"
    master = index.read_text("utf-8")
    first = folder / original(master)[1]["URI"].strip('"')
    # 변환기마다 첫 시각이 0이 아니에요. 소리1과 다르면 소리2가 그만큼 어긋나요.
    probe = ffmpeg("-i", first, *"-map 0:a:0 -t 0 -f null -".split())
    start = re.search(r"start: ([\d.]+)", probe)[1]
    out = folder / "description" / str(version)
    # 이미 있으면 멈춰요. CDN에 예전 소리가 남으니 덮어쓰지 않고 version을 올려요(I2).
    out.mkdir(parents=True)
    try:
        ffmpeg(
            *("-i", sound, *"-map 0:a:0 -c:a aac -b:a 128k -ar 48000 -ac 2".split()),
            *f"-output_ts_offset {start} -muxdelay 0 -muxpreload 0".split(),
            *"-f hls -hls_time 6 -hls_playlist_type vod".split(),
            *("-hls_segment_filename", out / "%04d.ts", out / "index.m3u8"),
        )
        gap = seconds(out / "index.m3u8") - seconds(first)
        if abs(gap) > 0.5:
            raise ValueError(f"소리2의 길이가 소리1과 {gap:+.1f}초 달라요.")
    except Exception:
        shutil.rmtree(out)
        raise
    index.write_text(add_line(master, version), "utf-8", newline="\n")


if __name__ == "__main__":
    add_sound(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]))
