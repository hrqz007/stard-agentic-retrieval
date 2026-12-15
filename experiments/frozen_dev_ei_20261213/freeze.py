"""Lock the original training algorithm and a train-only deployment fit."""
from pathlib import Path
import sys, json, datetime, hashlib, re, random, math
from collections import Counter,defaultdict
P=Path(__file__).resolve().parent
B=P.parent
J=B/"joint_agent_ei_20261213"
V=B/"onepass_agent_20261213"
sys.path.insert(0,str(J))
import agent as ag, joint, design as six
from depth import K,old,checked,seal,pack,sha,digest,cost
from commit_actions import make_matched
sys.path.insert(0,str(V))
from controller_run import preaudit,train,predict,estimate,vector,calibrate,route
from prepare import signals,grouped,norm,grams
from replay import decode
sys.path.insert(0,str(B/"src"))
import rank
ag.P=P
rank.tok.tmp_dir=str(P)
rank.DATA=B/"data"
SEED=20261213
cfgpath=B/"runs/pilot100/cloud/config.json"
cfg=json.loads(cfgpath.read_bytes())
assert cfg["url"]==old.API and cfg["settings"]["model"]==old.MODEL
assert cfgpath.read_bytes()==(B/"runs/rest1135/cloud/config.json").read_bytes()
commit="bae10e1f358685446c3af4b15e7b94724f83bc9e"
files={"dev.query.txt":("110a542d6736ba194456ba398f8a99c5f808a1e0",28246),
       "qrels.dev.tsv":("b34ed70d199ffa15d23f0383379d68d4654d8847",4787)}
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(name,data):
    seal(P/name,pack(data))
def lines(name,rows):
    seal(P/name,b"".join(map(pack,rows)))
def read(name):
    return json.loads((P/name).read_bytes())
def rows(name):
    return list(map(json.loads,(P/name).read_bytes().splitlines()))
def verify():
    doc=read("lock.json")
    for f,h in doc["sources"].items():
        assert digest(B/f)==h,f
    return read("params.json")
def freeze():
    assert not any((P/"data").iterdir()) and not (P/"lock.json").exists()
    x,y=preaudit()
    data=list(zip(x,y,strict=True))
    cv=[]
    for fold in range(5):
        training=[(v,o) for v,o in data if v["fold"]!=fold]
        val=[v for v,o in data if v["fold"]==fold]
        assert len(training)==988 and len(val)==247
        assert not {v["group"] for v,o in training}&{v["group"] for v in val}
        model,coef=train(training,59)
        cv.extend((predict(model,vector(v)),estimate(v,coef)) for v in val)
    price=calibrate(cv,.78)
    model,coef=train(data,59)
    save("params.json",dict(model=model,coef=coef,prices={"Full":price}))
    paths=[P/f for f in ("protocol.md","freeze.py","pipeline.py","calls.py","params.json")]
    paths+=[J/f for f in ("joint.py","agent.py","commit_actions.py","protocol.md")]
    paths+=[V/f for f in ("prepare.py","replay.py","controller_run.py","ridge.py","paired.json","outcomes.jsonl")]
    paths+=[six.P/"design.py",six.D/"depth.py",ag.OLD/"evidence.py",ag.OLD/"invoke.py",cfgpath,
        B/"src/rank.py",B/"src/partition.py",B/"src/rewrite.py",B/"data/corpus.jsonl",B/"data/train.query.txt"]
    hashes={str(f.relative_to(B)):digest(f) for f in paths}
    save("lock.json",dict(utc=now(),commit=commit,git=files,sources=hashes,train=len(x),group_count=len({v["group"] for v in x}),
         price=price,coef=coef,seed=SEED,settings=cfg["settings"],python=sys.version,jieba=rank.jieba.__version__))
    assert verify()["prices"]["Full"]==price
    print("SEALED",digest(P/"lock.json"),price,len(hashes),now())
if __name__=="__main__":
    freeze()
