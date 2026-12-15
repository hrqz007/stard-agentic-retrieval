"""Verify a sanitized release and rebuild its paper tables offline. Python 3.12."""
import argparse
import csv
import io
import re
from pathlib import Path

from metrics import score
from reference import COMMIT, HASH, LICENSE, checkout
from schema import (ARMS, FROZEN, METHODS, N, VERSION, baselines, fields,
                    lines, load, number, pack, require, sha, validate)

CODE=("replay.py","schema.py","metrics.py","reference.py","boot_groups.py")
TABLES=("main.csv","paired.csv","per_query.csv","origins.csv","behavior.csv")
DATA=("baselines.jsonl","predictions.jsonl","traces.jsonl","evaluation/index.jsonl")
BUNDLE=(*CODE,"README.md","STARD-LICENSE",".gitattributes","protocol.json","manifest.json",*DATA,
        *("tables/"+n for n in TABLES))
PROMPTS=("prompts/plan.json","prompts/evidence.json","prompts/free.json")


def protocol():
    return dict(schema=VERSION,freeze=FROZEN,source=COMMIT,source_sha256=HASH,
                methods=list(METHODS),model="deepseek-flash",thinking="enabled",reasoning_effort="high",
                primary="macro Recall@10",ranking_limit=10,repair_limit=1,
                assisted={"seed":"E12P","rounds":1,"per_expression":30,"max_issues":3},
                free={"depth":[10,20,30,50,100,200],"max_search":5,"max_check":2,"max_pool":200},
                rrf_constant=60,protected=5)


def csv_bytes(items):
    stream=io.StringIO(newline="")
    writer=csv.DictWriter(stream,fieldnames=list(items[0]),lineterminator="\n")
    writer.writeheader()
    for item in items:
        writer.writerow({k:format(v,".12f") if isinstance(v,float) else v for k,v in item.items()})
    return stream.getvalue().encode()


def manifest_paths(fixture):
    return sorted([*BUNDLE,*(() if fixture else PROMPTS)])


def checksums(folder,fixture):
    return "".join(sha(folder/name)+"  "+name+"\n" for name in manifest_paths(fixture)).encode()


def combine(root,count):
    seeds=list(lines(root/DATA[0]))
    predictions=list(lines(root/DATA[1]))
    traces=list(lines(root/DATA[2]))
    require(len(seeds)==count and len(predictions)==count*6 and len(traces)==count*3,"incomplete matrix")
    rows=[]
    for i,seed in enumerate(seeds):
        fields(seed,"qid seed")
        require(number(seed["qid"],0,count-1)==i,"seed order")
        row={"qid":i,"seed":seed["seed"]}
        ranks=baselines(row["seed"])
        for j,method in enumerate(METHODS):
            pred=predictions[6*i+j]
            fields(pred,"qid method status ordered_doc_ids")
            require(number(pred["qid"],0,count-1)==i and pred["method"]==method,"ranking order")
            ids=pred["ordered_doc_ids"]
            if method not in ARMS:
                require(pred["status"]=="ok" and pack(ids)==pack(ranks[method]),"baseline mismatch")
                continue
            trace=traces[3*i+ARMS.index(method)]
            fields(trace,"qid method trace")
            require(number(trace["qid"],0,count-1)==i and trace["method"]==method,"trace order")
            row[method]=dict(status=pred["status"],ranking=ids,trace=trace["trace"])
        validate(row)
        rows.append(row)
    return rows


def reproduce(root,source=None,output=None,allow_fixture=False):
    meta=load(root/"manifest.json")
    fields(meta,"kind questions rows dates python seal schema")
    fixture=meta["kind"]=="synthetic"
    require((fixture and allow_fixture) or meta["kind"]=="formal","synthetic: use --allow-fixture")
    require(meta["schema"]==VERSION and re.fullmatch("[a-f0-9]{64}",meta["seal"]),"unknown protocol")
    n=number(meta["questions"],2,49) if fixture else number(meta["questions"],N,N)
    require(meta["rows"]==6*n,"wrong row count")
    require(all(not (root/name).is_symlink() for name in (*manifest_paths(fixture),"SHA256SUMS")),
            "links are not permitted")
    require((root/"SHA256SUMS").read_bytes()==checksums(root,fixture),"release checksum mismatch")
    require(sha(root/"STARD-LICENSE")==LICENSE,"missing upstream license")
    require(load(root/"protocol.json")==protocol(),"configuration mismatch")
    rows=combine(root,n)
    labels=list(lines(root/"evaluation/index.jsonl"))
    if source:
        require(not fixture and checkout(source)==labels,"STARD reconstruction differs")
    tables=score(rows,labels,fixture)
    rebuilt={name:csv_bytes(records) for name,records in tables.items()}
    for name,raw in rebuilt.items():
        require((root/"tables"/name).read_bytes()==raw,"reproduction mismatch: "+name)
    if output is not None:
        output.mkdir(exist_ok=False,parents=True)
        for name,raw in rebuilt.items():
            (output/name).write_bytes(raw)
    return f'{meta["kind"]}: {n} queries, {n*6} rankings, {n*3} traces, {len(rebuilt)} tables verified'


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-fixture",action="store_true")
    parser.add_argument("--check-stage",action="store_true",help="Require a clean export directory before publishing")
    parser.add_argument("--source",type=Path,help="Optional local upstream data directory")
    parser.add_argument("--out",type=Path,help="Optional new directory for identical CSV tables")
    args=parser.parse_args()
    root=Path(__file__).resolve().parent
    if args.check_stage:
        names=set(manifest_paths(load(root/"manifest.json")["kind"]=="synthetic"))|{"SHA256SUMS"}
        require(not any(p.is_symlink() for p in root.rglob("*")) and
                {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}==names,
                "unexpected or missing file in staging area")
    print(reproduce(root,args.source,args.out,args.allow_fixture))
