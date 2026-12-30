"""라이브 영상 지연(M2)을 10번 재요. 하는 방법은 measure-delay.md에 있어요.

python measure_delay.py <시청 주소. 예: https://CDN/hls/live>
시계가 그려진 시험 방송을 이 컴퓨터의 1935번으로 보내고, Edge로 틀어서 화면 속 시계를 읽어요.
보내는 시계와 읽는 시계가 같은 컴퓨터의 것이라 시계를 맞출 필요가 없어요.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

EDGE = os.environ.get("EDGE", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
IMAGE = "bluenviron/mediamtx:1.23.0-ffmpeg"
W, H, FPS, ZOOM = 64, 36, 30, 20  # 64x36으로 그리고 20배 키워 720p로 보내요.
# 숫자 모양. 세로 5줄이고, 한 줄의 3칸을 0~7로 적어요(5는 켬, 끔, 켬).
ROWS = {
    "0": "75557", "1": "26227", "2": "71747", "3": "71717", "4": "55711", "5": "74717",
    "6": "74757", "7": "71111", "8": "75757", "9": "75717", ":": "02020", ".": "00002",
}  # fmt: skip

PAGE = """<!doctype html><meta charset="utf-8">
<video muted autoplay playsinline width="1280" height="720"></video>
<script src="https://cdn.jsdelivr.net/npm/hls.js@1.7.5/dist/hls.min.js"></script>
<script>
const url = URL_HERE, video = document.querySelector('video'), rows = []
const canvas = document.createElement('canvas'), pen = canvas.getContext('2d', { willReadFrequently: true })
const post = (path, body) => fetch(path, { method: 'POST', body })
const sleep = (ms) => new Promise((done) => setTimeout(done, ms))
let stalls = 0, settled = false
// 화면 맨 윗줄의 64칸이 시각이에요. 뒤 32칸은 앞 32칸을 뒤집은 것이라, 다르면 잘못 읽은 거예요.
function read() {
  const now = Date.now()
  canvas.width = video.videoWidth
  canvas.height = video.videoHeight + 80
  pen.drawImage(video, 0, 0)
  const cell = video.videoWidth / 64, line = pen.getImageData(0, Math.floor(cell), canvas.width, 1).data
  const bits = Array.from({ length: 64 }, (_, i) => line[Math.floor((i + 0.5) * cell) * 4] > 127)
  if (bits.some((bit, i) => i < 32 && bit === bits[i + 32])) throw new Error('화면의 시계를 읽지 못했어요')
  const shown = bits.slice(0, 32).reduce((sum, bit) => sum * 2 + bit, 0)
  pen.fillStyle = 'white'
  pen.fillRect(0, video.videoHeight, canvas.width, 80)
  pen.fillStyle = 'black'
  pen.font = '48px monospace'
  const clock = new Date(now)
  pen.fillText(`지금 ${clock.toTimeString().slice(0, 8)}.${String(clock.getMilliseconds()).padStart(3, '0')}`, 20, video.videoHeight + 55)
  return (now % 2 ** 32 - shown + 2 ** 32) % 2 ** 32
}
async function main() {
  while (!(await fetch(url, { cache: 'no-store' }).catch(() => ({}))).ok) await sleep(1000)
  video.addEventListener('waiting', () => { if (settled) stalls++ })
  while (rows.length < 10) { // 언제 들어왔는지에 따라 지연이 달라서, 매번 새로 틀어요.
    const hls = new Hls({ maxMaxBufferLength: 60 }) // attachHls.ts와 같은 값
    hls.loadSource(url)
    hls.attachMedia(video)
    await new Promise((done) => video.addEventListener('playing', done, { once: true }))
    settled = true
    await sleep(3000) // 처음 재생할 때의 흔들림은 빼요.
    rows.push(await new Promise((done, fail) => video.requestVideoFrameCallback(() => { try { done(read()) } catch (e) { fail(e) } })))
    settled = false
    hls.destroy()
  }
  await post('/capture', await new Promise((done) => canvas.toBlob(done)))
  await post('/result', JSON.stringify({ rows, stalls }))
}
main().catch((error) => post('/result', JSON.stringify({ error: String(error) })))
</script>"""


def frame(ms):
    """시각이 그려진 흑백 화면 하나. 위는 기계가 읽는 칸, 가운데는 사람이 읽는 숫자예요."""
    bits = f"{ms % 2**32:032b}"
    picture = bytearray(W * H)
    for y in range(4):
        picture[y * W : (y + 1) * W] = bytes(255 * (b == "1") for b in bits) + bytes(
            255 * (b == "0") for b in bits
        )
    text = time.strftime("%H:%M:%S", time.localtime(ms / 1000)) + f".{ms % 1000:03}"
    for k, letter in enumerate(text):
        for y, row in enumerate(ROWS[letter]):
            for x in range(3):
                picture[(16 + y) * W + 8 + k * 4 + x] = 255 * (int(row) >> (2 - x) & 1)
    return bytes(picture)


def broadcast(pipe, stop):
    start, n = time.time(), 0
    while not stop.is_set():
        time.sleep(max(0, start + n / FPS - time.time()))
        try:
            pipe.write(frame(time.time_ns() // 1_000_000))
            pipe.flush()
        except OSError:  # 방송이 끊기면 main이 알려요.
            return
        n += 1


def running(name):
    state = subprocess.run(["docker", "ps", "-q", "-f", f"name={name}"], capture_output=True)
    return bool(state.stdout.strip())


def main():
    live_id = f"delay-{int(time.time())}"
    url = f"{sys.argv[1].rstrip('/')}/{live_id}/index.m3u8"
    password = os.environ.get("LIVE_PASS")  # 송출 도우미(relay.sh)를 거치면 필요 없어요.
    to = f"rtmp://host.docker.internal/live/{live_id}"
    to += f"?user=pub&pass={password}" if password else ""
    result, done = {}, threading.Event()
    capture = Path(tempfile.gettempdir()) / f"{live_id}.png"

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(PAGE.replace("URL_HERE", json.dumps(url)).encode())

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(204)
            self.end_headers()
            if self.path == "/capture":
                capture.write_bytes(body)
            else:
                result.update(json.loads(body))
                done.set()

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # OBS처럼 720p 30장, 4Mbps, 키프레임 2초로 보내요.
    ffmpeg = subprocess.Popen(
        ["docker", "run", "--rm", "-i", "--name", live_id, "--entrypoint", "ffmpeg", IMAGE]
        + f"-loglevel error -f rawvideo -pix_fmt gray -s {W}x{H} -r {FPS} -i -".split()
        + f"-vf scale={W * ZOOM}:{H * ZOOM}:flags=neighbor,format=yuv420p -c:v libx264".split()
        + f"-preset veryfast -g {FPS * 2} -b:v 4M -minrate 4M -maxrate 4M -bufsize 4M".split()
        + ["-x264-params", "nal-hrd=cbr:scenecut=0", "-f", "flv", to],
        stdin=subprocess.PIPE,
    )
    # 켜지기 전에 보낸 화면은 한꺼번에 몰려 나가서, 켜진 뒤부터 보내요.
    while ffmpeg.poll() is None and not running(live_id):
        time.sleep(0.5)
    stop = threading.Event()
    sender = threading.Thread(target=broadcast, args=(ffmpeg.stdin, stop))
    sender.start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        edge = subprocess.Popen(
            [EDGE, "--headless=new", "--mute-audio", "--no-first-run", f"--user-data-dir={profile}"]
            + [f"http://127.0.0.1:{server.server_port}/"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            end = time.time() + 180
            while not done.wait(1):
                if ffmpeg.poll() is not None:
                    sys.exit("방송이 끊겼어요. 1935번에 받는 프로그램이 켜져 있는지 봐 주세요.")
                if time.time() > end:
                    sys.exit("3분 안에 재지 못했어요. 시청 주소가 맞는지 봐 주세요.")
        finally:
            stop.set()
            sender.join()
            try:
                ffmpeg.stdin.close()
            except OSError:
                pass
            ffmpeg.wait(20)
            edge.terminate()
            edge.wait(10)
    if "error" in result:
        sys.exit(result["error"])
    seconds = [ms / 1000 for ms in result["rows"]]
    print("잰 값(초):", *(f"{s:.2f}" for s in seconds))
    print(
        f"평균 {sum(seconds) / len(seconds):.2f}초, 가장 짧음 {min(seconds):.2f}초, 가장 김 {max(seconds):.2f}초"
    )
    print(f"재는 동안 멈춤 {result['stalls']}번. 마지막 화면: {capture}")


if __name__ == "__main__":
    main()
