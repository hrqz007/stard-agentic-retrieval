"""Single STARD question set; keep all original positive relevance judgments."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

R = Path(__file__).resolve().parent
B = R.parent
S = R / "source"
COMMIT = "bae10e1f358685446c3af4b15e7b94724f83bc9e"
PINS = {
    B/"data/train.query.txt": "78584b536fcd975dd23827cf0b9b81dbadba08cfb20244fd369adb7b540a987c",
    B/"data/qrels.train.tsv": "f8fe6531287326d06ef541a0e02f16fd59ccf324ce736537aeb9b5208c8a9fc9",
    B/"frozen_dev_ei_20261213/data/dev.query.txt": "590e207b804c2829504040f14d7b4c19a64ba78e5f9e91f904fa2755d1ab47c4",
    S/"qrels.dev.tsv": "3f2cab03a9672b3f1179d7452819a985404a2cafb264f2cf6e4d0b1744b94ba2",
    B/"data/corpus.jsonl": "15c77a1333d947ec88cf4cb4c99d70dafd946ec91d35f2bbc77824817c7f7fa4",
}

def digest(raw):
    return sha256(raw).hexdigest()

def load_lines(p):
    raw=p.read_bytes()
    if digest(raw)!=PINS[p]:
        raise ValueError("Unpinned file: "+p.name)
    return raw.decode("utf-8-sig").splitlines()

def inputs():
    qset={}
    pairs=defaultdict(list)
    for name,location in [("train",B/"data"),("dev",B/"frozen_dev_ei_20261213/data")]:
        sub={}
        for line in load_lines(location/(name+".query.txt")):
            qid,text=line.split("\t",1)
            i=int(qid)
            assert i not in qset and i not in sub
            sub[i]=text
        qset.update(sub)
        if name=="train":
            rows=(s.split() for s in load_lines(B/"data/qrels.train.tsv"))
            positive=((int(i),int(d)) for i,_,d,r in rows if int(r)>0)
        else:
            rows=(s.split("\t") for s in load_lines(S/"qrels.dev.tsv"))
            positive=((int(i),int(d)) for i,d in rows)
        for i,d in positive:
            assert i in sub
            pairs[i].append(d)
    assert len(qset)==1543 and set(qset)==set(pairs)
    assert all(ds and len(ds)==len(set(ds)) for ds in pairs.values())
    needed={d for ds in pairs.values() for d in ds}
    docs={d["id"]:d for d in map(json.loads,load_lines(B/"data/corpus.jsonl")) if d["id"] in needed}
    assert docs.keys()==needed
    return qset,pairs,docs

def compare(qset,pairs,docs):
    import hashlib
    raw=(S/"queries.json").read_bytes()
    assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()=="4eb74f2bafdda56e1fd7ac9333047fd4ca81e50e"
    source=json.loads(raw)
    original={int(q["query_id"]):q for q in source}
    assert len(source)==len(qset) and original.keys()==qset.keys()
    stats=Counter()
    for i,q in original.items():
        stats["question_text_same"]+=int(q["问题"]==qset[i])
        stats["doc_set_same"]+=int(Counter(map(int,q["match_id"]))==Counter(pairs[i]))
        stats["doc_order_same"]+=int(list(map(int,q["match_id"]))==pairs[i])
        stats["names_same"]+=int(Counter(q["match_name"])==Counter(docs[d]["name"] for d in pairs[i]))
    return dict(stats)
if __name__=="__main__":
    qs,gold,docs=inputs()
    print(len(qs),len(gold),len(docs),sum(map(len,gold.values())),Counter(map(len,gold.values())))
    if (S/"queries.json").is_file():
        print(compare(qs,gold,docs))
