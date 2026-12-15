"""Fetch only pinned public training files. No checkout or remote code."""
from pathlib import Path
from urllib.request import Request, urlopen
import hashlib
import json
import time

COMMIT = "bae10e1f358685446c3af4b15e7b94724f83bc9e"
FILES = {
    "LICENSE": ("618e16d1f2e9b1d62aed1057775f8e63299cd584", 1062),
    "data/example/train.query.txt": ("846d4fc1c93541a44306aa06c5bb520006d1c955", 106019),
    "data/example/qrels.train.tsv": ("ef6b82ff17385e2efb192123078226d3229d57d1", 29346),
    "data/corpus.jsonl": ("10125ba86de8adeacca45f61f6d8129d464e203c", 24120549),
}
data = Path("data")
data.mkdir(exist_ok=True)
manifest = {}
for path, (digest, n) in FILES.items():
    dest = data / Path(path).name
    for attempt in range(3):
        try:
            if dest.exists():
                buf = dest.read_bytes()
            else:
                url = f"https://api.github.com/repos/oneal2000/STARD/git/blobs/{digest}"
                if attempt == 1:
                    url = f"https://raw.githubusercontent.com/oneal2000/STARD/{COMMIT}/{path}"
                with urlopen(Request(url, headers={"Accept": "application/vnd.github.raw+json"}), timeout=35) as r:
                    buf = r.read(n + 1)
            assert len(buf) == n and hashlib.sha1(f"blob {n}\0".encode() + buf).hexdigest() == digest
            break
        except Exception as exc:
            print(path, type(exc).__name__, flush=True)
            if dest.exists() or attempt == 2:
                raise
            time.sleep(1)
    if not dest.exists():
        with dest.open("xb") as f:
            f.write(buf)
    lines = buf.decode("utf-8-sig").splitlines()
    manifest[path] = dict(bytes=n, lines=len(lines), sha256=hashlib.sha256(buf).hexdigest(), git=digest)
    print(dest, len(lines), "OK", flush=True)
    if path.endswith(".jsonl"):
        print("corpus keys", list(json.loads(lines[0])))
    if path.endswith((".tsv", ".txt")):
        print("tsv shape", [len(x) for x in lines[0].split("\t")], "first ID", lines[0].split("\t")[0][:8])
(data/"manifest.json").write_text(json.dumps(dict(commit=COMMIT, files=manifest), indent=2))
