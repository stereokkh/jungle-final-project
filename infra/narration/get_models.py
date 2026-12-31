"""models.txt에 적힌 모델을 받아요. 받은 파일이 적힌 값(sha256)과 다르면 멈춰요."""

import hashlib
import sys
import time
from pathlib import Path
from urllib.request import urlopen

here, target = Path(__file__).parent, Path(sys.argv[1])
for line in (here / "models.txt").read_text(encoding="utf-8").splitlines():
    want, name, url = line.split()
    file = target / name
    file.parent.mkdir(parents=True, exist_ok=True)
    for left in (2, 1, 0):
        try:
            seen = hashlib.sha256()
            with urlopen(url, timeout=60) as got, file.open("wb") as out:
                while part := got.read(1 << 20):
                    seen.update(part)
                    out.write(part)
            break
        except OSError as why:
            print(f"다시 받아요: {name} ({why})", flush=True)
            if not left:
                raise
            time.sleep(3)
    if seen.hexdigest() != want:
        raise SystemExit(f"받은 파일이 달라요: {name}")
    print(name, flush=True)
