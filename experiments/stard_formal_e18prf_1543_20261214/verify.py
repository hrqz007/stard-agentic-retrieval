"""Verify the published tables offline using the Python standard library."""
import hashlib
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parent
def run(*args):
    subprocess.run([sys.executable, "-B", "-S", *args], cwd=root, check=True)

def check():
    if not __debug__:
        raise ValueError("Run without -O")
    manifest = (root/"CHECKSUMS.sha256").read_text(encoding="ascii").splitlines()
    for line in manifest:
        sha, name = line.split("  ", 1)
        path = (root/name).resolve()
        if not path.is_relative_to(root) or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise ValueError("File mismatch: " + name)
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        run("replay/replay.py","--check-stage","--out",work/"tables")
        run("supplement.py","replay",work/"supplement")
        run("compare.py","replay",work/"ranking_check.json")
        run("robust.py","replay","signals.json",work/"robustness.json")
        for name in ("supplement/groups.json", "supplement/brief.json", "supplement/detail.csv",
                     "ranking_check.json", "robustness.json"):
            if (root/name).read_bytes() != (work/name).read_bytes():
                raise ValueError("Offline result mismatch: " + name)
    print("Verified",len(manifest),"files, 5 tables and 5 supplemental outputs.")

if __name__ == "__main__":
    check()
