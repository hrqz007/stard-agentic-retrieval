"""Evaluation-only: rebuild numeric judgments from a pinned STARD checkout."""
import json
from collections import defaultdict
from pathlib import Path

from boot_groups import clusters
from schema import N, NDOC, PILOT, docs, number, require, sha

COMMIT="bae10e1f358685446c3af4b15e7b94724f83bc9e"
HASH={
    "train.query.txt":"78584b536fcd975dd23827cf0b9b81dbadba08cfb20244fd369adb7b540a987c",
    "qrels.train.tsv":"f8fe6531287326d06ef541a0e02f16fd59ccf324ce736537aeb9b5208c8a9fc9",
    "dev.query.txt":"590e207b804c2829504040f14d7b4c19a64ba78e5f9e91f904fa2755d1ab47c4",
    "qrels.dev.tsv":"3f2cab03a9672b3f1179d7452819a985404a2cafb264f2cf6e4d0b1744b94ba2",
    "corpus.jsonl":"15c77a1333d947ec88cf4cb4c99d70dafd946ec91d35f2bbc77824817c7f7fa4",
}
LICENSE="6391f9ffd23b2b0c52fc5e242218b0352dd944134c35439a3563762431393742"


def rebuild(paths):
    for name,digest in HASH.items():
        require(sha(paths[name])==digest, "wrong STARD version: "+name)
    queries={}
    truth=defaultdict(list)
    for split in ("train","dev"):
        active=set()
        for line in paths[split+".query.txt"].read_text("utf-8-sig").splitlines():
            key,text=line.split("\t",1)
            i=number(int(key),0,N-1)
            require(i not in queries, "duplicate question")
            queries[i]=text
            active.add(i)
        for line in paths["qrels."+split+".tsv"].read_text("utf-8-sig").splitlines():
            if split=="train":
                key,_,d,rel=line.split()
                if int(rel)<=0:
                    continue
            else:
                key,d=line.split("\t")
            require(int(key) in active,"label without query")
            truth[int(key)].append(int(d))
    require(set(queries)==set(truth)==set(range(N)), "wrong STARD coverage")
    require(sum(map(len,truth.values()))==2717 and len(set().union(*truth.values()))==1445,
            "incorrect judgment count")
    groups={}
    for g in clusters([queries[i] for i in range(N)]):
        for i in g:
            groups[i]=min(g)
    return [dict(qid=i,positive_ids=sorted(docs(truth[i],1,NDOC)),group=groups[i]) for i in range(N)]


def checkout(root):
    paths={}
    for name,h in HASH.items():
        valid=next((p for p in Path(root).rglob(name) if p.is_file() and sha(p)==h),None)
        require(valid is not None, "missing pinned file: "+name)
        paths[name]=valid
    return rebuild(paths)
