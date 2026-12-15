"""Fetch pinned source data outside the published tree. No code is downloaded."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import urllib.request

root = Path(__file__).resolve().parents[1]
spec = json.loads((root / "reproduction/replay/protocol.json").read_bytes())
parser = argparse.ArgumentParser()
parser.add_argument("destination", type=Path)
dest = parser.parse_args().destination.resolve()
if dest.is_relative_to(root):
    parser.error("Choose a private directory outside this repository")
dest.mkdir(mode=0o700, parents=True, exist_ok=True)
for name, digest in spec["source_sha256"].items():
    path = dest / name
    folder = "data/" if name == "corpus.jsonl" else "data/example/"
    url = f"https://raw.githubusercontent.com/oneal2000/STARD/{spec['source']}/{folder}{name}"
    if path.exists():
        data = path.read_bytes()
    else:
        with urllib.request.urlopen(url, timeout=100) as response:
            data = response.read(30_000_000)
    if sha256(data).hexdigest() != digest:
        raise SystemExit("Digest mismatch: " + name)
    if not path.exists():
        with path.open("xb") as fp:
            fp.write(data)
    print("OK", name, len(data))

