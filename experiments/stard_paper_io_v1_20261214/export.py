"""Private release builder. Audit, seal and export are separate offline actions."""
import argparse
import hashlib
import json
import platform
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from replay import (CODE, PROMPTS, checksums, csv_bytes, manifest_paths,
                    protocol, reproduce)
from schema import (ARMS, METHODS, N, VERSION, baselines, load, pack,
                    require, sha, validate)
from vault import BASE, LOCK, ROOT, Study, commit, initial, program, sources


def inventory(run):
    names={str(i)+".json" for i in range(N)}
    require(names=={p.name for p in (run/"records").iterdir()}, "incomplete or extra records")
    require({str(i) for i in range(N)}=={p.name for p in (run/"calls").iterdir()},
            "incomplete or extra call folders")
    digest=hashlib.sha256()
    for folder in ("records","calls"):
        for path in sorted((run/folder).rglob("*")):
            require(not path.is_symlink(), "symbolic link in private study")
            if path.is_file():
                digest.update(pack([str(path.relative_to(run)),sha(path)]))
    return {"config":sha(run/"config.json"),"inventory":digest.hexdigest(),"program":program()}


def seal(run):
    # No transport: every frozen decision must replay from its saved receipt.
    import fcntl
    with (run/"config.json").open("rb") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        require(not (run/"seal.json").exists(),"study already sealed")
        study=Study(run)
        before=inventory(run)
        for i in range(N):
            study.collect(i)
        require(before==inventory(run),"records changed during audit")
        commit(run/"seal.json",dict(**before,at=datetime.now(timezone.utc).isoformat()))


def verify_seal(run):
    spec=load(run/"seal.json")
    end=spec.pop("at")
    require(spec==inventory(run),"changed or incomplete run")
    cfg=load(run/"config.json")
    require(cfg["program"]==program(),"different recorder")
    return [datetime.fromisoformat(t).date().isoformat() for t in (cfg["created"],end)]


def reference_paths():
    return {"train.query.txt":BASE/"data/train.query.txt",
            "dev.query.txt":BASE/"frozen_dev_ei_20261213/data/dev.query.txt",
            "qrels.train.tsv":BASE/"data/qrels.train.tsv",
            "qrels.dev.tsv":BASE/"stard_all_gold_v3_20261213/source/qrels.dev.tsv",
            "corpus.jsonl":BASE/"data/corpus.jsonl"}


def audit():
    """Read-only format checks. No model, retrieval or metric computation."""
    from reference import HASH,LICENSE
    pins=sources()
    for name,path in reference_paths().items():
        require(sha(path)==HASH[name],"source digest mismatch")
    require(sha(BASE/"data/LICENSE")==LICENSE,"upstream notice mismatch")
    for i,seed,protected,both in initial():
        ranks=baselines(seed)
        require(ranks["E12"]==both and ranks["E12P"]==protected,"fusion mismatch")
    print(f"READ ONLY: {len(pins)} pins; {N} seed inputs; no study or predictions created")


def write_lines(path,rows):
    with path.open("xb") as fp:
        for row in rows:
            fp.write(pack(row))


def build(folder,rows,labels,dates,seal_hash,fixture=False):
    from metrics import score
    from reference import LICENSE
    n=len(rows)
    require(n==len(labels) and (2<=n<50 if fixture else n==N),"wrong mode")
    require(len(dates)==2 and all(datetime.fromisoformat(t).date().isoformat()==t for t in dates),
            "dates required")
    for name in CODE:
        shutil.copyfile(ROOT/name,folder/name)
    shutil.copyfile(ROOT/"PUBLIC.md",folder/"README.md")
    (folder/".gitattributes").write_bytes(b"* -text\n")
    notice=BASE/"data/LICENSE"
    require(sha(notice)==LICENSE,"license mismatch")
    shutil.copyfile(notice,folder/"STARD-LICENSE")
    if not fixture:
        (folder/"prompts").mkdir()
        for file,rel in zip(PROMPTS,("stard_e17_paired15_20261214/prompts.json",
                                     "stard_e18_e12p15_20261214/prompts.json",
                                     "stard_e18af_15_20261214/free.json"),strict=True):
            template=json.loads((LOCK/"snapshot"/rel).read_bytes())
            if file==PROMPTS[0]:
                template={k:template[k] for k in ("common","plan","retry")}
            commit(folder/file,template)
    (folder/"tables").mkdir()
    (folder/"evaluation").mkdir()
    commit(folder/"manifest.json",dict(kind="synthetic" if fixture else "formal",questions=n,
           rows=6*n,dates=dates,python=platform.python_version(),seal=seal_hash,schema=VERSION))
    commit(folder/"protocol.json",protocol())
    preds=[]
    traces=[]
    for i,row in enumerate(rows):
        ranks,_=validate(row)
        require(i==row["qid"],"qid mismatch")
        for m in METHODS:
            status=row[m]["status"] if m in ARMS else "ok"
            preds.append(dict(qid=i,method=m,status=status,ordered_doc_ids=ranks[m]))
            if m in ARMS:
                traces.append(dict(qid=i,method=m,trace=row[m]["trace"]))
    write_lines(folder/"baselines.jsonl", (dict(qid=r["qid"],seed=r["seed"]) for r in rows))
    write_lines(folder/"predictions.jsonl",preds)
    write_lines(folder/"traces.jsonl",traces)
    write_lines(folder/"evaluation/index.jsonl",labels)
    for name,items in score(rows,labels,fixture).items():
        (folder/"tables"/name).write_bytes(csv_bytes(items))
    require({str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()}==
            set(manifest_paths(fixture)),"unexpected export file")
    (folder/"SHA256SUMS").write_bytes(checksums(folder,fixture))
    return reproduce(folder,allow_fixture=fixture)


def release(run,dest):
    require(not dest.exists() and dest.parent.is_dir() and not dest.resolve().is_relative_to(run.resolve()),
            "use a new external directory")
    sources()
    dates=verify_seal(run)
    fingerprint=sha(run/"seal.json")
    rows=[load(run/"records"/f"{i}.json") for i in range(N)]
    require(dates==verify_seal(run) and fingerprint==sha(run/"seal.json"),"input changed")
    # Only a sealed prediction set reaches the reference reader.
    from reference import rebuild
    labels=rebuild(reference_paths())
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        stage=Path(temp)/"candidate"
        stage.mkdir()
        result=build(stage,rows,labels,dates,fingerprint)
        require(not dest.exists() and fingerprint==sha(run/"seal.json"),"destination or seal changed")
        stage.rename(dest)
    print("LOCAL ONLY; manual review required.",result)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="action",required=True)
    sub.add_parser("audit")
    sub.add_parser("seal").add_argument("run",type=Path)
    out=sub.add_parser("release")
    out.add_argument("run",type=Path)
    out.add_argument("dest",type=Path)
    args=parser.parse_args()
    if args.action=="audit":
        audit()
    elif args.action=="seal":
        seal(args.run)
    else:
        release(args.run,args.dest)
