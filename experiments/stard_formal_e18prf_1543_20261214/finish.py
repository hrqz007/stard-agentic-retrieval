"""Offline-only gate. No model client is passed to verification or table construction."""
import hashlib, json, subprocess, sys, os, time
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from tempfile import TemporaryDirectory
from datetime import datetime, timezone, timedelta
from shutil import copyfile

ROOT=Path(__file__).resolve().parent
IO=ROOT.parent/"stard_paper_io_v1_20261214"
CAND=ROOT/"review-v1"
EXTRA=ROOT/"extra"
TZ=timezone(timedelta(hours=8))
TARGET=ROOT/"STARD-E18-1543-reproduction.zip"
def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def mark(stage):
    print(datetime.now(TZ).isoformat(),stage,flush=True)
    tmp=ROOT/"step.tmp"
    tmp.write_text(stage+"\n")
    tmp.replace(ROOT/"step")

def run(*args,stdlib=False):
    subprocess.run([sys.executable,"-B","-u",*(["-S"] if stdlib else []),*map(str,args)],cwd=ROOT,check=True)

def assemble():
    mark("verify public package")
    run(CAND/"replay.py","--check-stage",stdlib=True)
    with TemporaryDirectory(dir=ROOT) as scratch:
        rep=Path(scratch)/"analysis"
        run("supplement.py",CAND,rep,stdlib=True)
        assert all(sha(rep/n)==sha(EXTRA/n) for n in ["detail.csv","groups.json","brief.json"])
    sys.path.insert(0,str(IO))
    from replay import manifest_paths, checksums
    from schema import load,pack
    assert checksums(CAND,False)==(CAND/"SHA256SUMS").read_bytes()
    manifest=load(CAND/"manifest.json")
    assert manifest["kind"]=="formal" and manifest["seal"]==sha(ROOT/"private/seal.json")
    assert sum(1 for _ in (CAND/"predictions.jsonl").open("rb"))==9258
    assert sum(1 for _ in (CAND/"traces.jsonl").open("rb"))==4629
    public={f"replay/{name}":CAND/name for name in manifest_paths(False)+["SHA256SUMS"]}
    public.update({"supplement.py":ROOT/"supplement.py","README.md":ROOT/"REPRODUCE.md"})
    for n in ("groups.json","detail.csv","brief.json"):
        public["supplement/"+n]=EXTRA/n
    assert all(p.is_file() and not p.is_symlink() for p in public.values())
    import re
    for n,p in public.items():
        raw=p.read_bytes()
        assert not re.search(rb"(?i)(sk-[a-z0-9]{24,}|authorization.{0,3}bearer|/home/ubuntu/|[\w.-]+@[\w.-]+\.[a-z]{2,}|-----BEGIN [A-Z ]*PRIVATE KEY)",raw),n
        if n.endswith((".jsonl",".csv")):
            assert raw.isascii(),n
    mark("package")
    digest="".join(sha(p)+"  "+n+"\n" for n,p in sorted(public.items())).encode()
    if not TARGET.exists():
        with TemporaryDirectory(dir=ROOT) as scratch:
            temp=Path(scratch)/"bundle.zip"
            with ZipFile(temp,"x",compression=ZIP_DEFLATED,compresslevel=9) as arc:
                for n,p in sorted(public.items()):
                    arc.write(p,n)
                arc.writestr("CHECKSUMS.sha256",digest)
            temp.rename(TARGET)
    with ZipFile(TARGET) as arc:
        assert arc.testzip() is None and len(arc.namelist())==len(public)+1
        assert arc.read("CHECKSUMS.sha256")==digest and all(arc.read(n)==p.read_bytes() for n,p in public.items())
    print("archive",TARGET.stat().st_size,sha(TARGET),len(public)+1)
    mark("package verified")

def main():
    assert __debug__ and (ROOT/"complete.json").is_file() and not (ROOT/"STOP").exists()
    assert sha(IO/"FINAL.sha256")=="13095c60db8b95e6d9c7bb2630519113294744702c33e500e59ee5d3ae9527ed"
    for line in (IO/"FINAL.sha256").read_text().splitlines():
        h,path=line.split(maxsplit=1)
        assert sha(IO/path)==h
    mark("receipt reconciliation")
    run("account.py")
    if not (ROOT/"private/seal.json").exists():
        mark("blind replay and seal")
        run(IO/"export.py","seal","private")
    assert (ROOT/"private/seal.json").exists()
    if not CAND.exists():
        mark("join labels, score, bootstrap, verify")
        run(IO/"export.py","release","private","review-v1")
    if not EXTRA.exists():
        mark("supplementary analyses")
        run("supplement.py",CAND,EXTRA,stdlib=True)
    assemble()

if __name__=="__main__":
    assert sys.argv[1:]==["verify"]
    main()
