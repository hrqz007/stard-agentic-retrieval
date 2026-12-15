"""Offline fusion, using two sealed ranked lists only. No evaluation imports."""
from collections import Counter,defaultdict
from datetime import datetime,timezone,timedelta
from pathlib import Path
import os,hashlib,json,sys
P=Path(__file__).resolve().parent
V=P.parent/"stard_gap_1543_20261214"
UPSTREAM="e9312160ee08d12fda5dc174f742bbd86e46d9680cd57cb735ba0494c6f5d80d"
N=1543
assert __debug__
def now():
    return datetime.now(timezone(timedelta(hours=8))).isoformat()
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):
    return json.loads(p.read_bytes())
def rows(p):
    return [json.loads(x) for x in p.read_bytes().splitlines()]
def pack(x):
    return (json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"))+"\n").encode()
def save(n,x,lines=False):
    p=P/n
    with p.open("xb") as f:
        f.writelines(map(pack,x if lines else [x]))
        f.flush()
        os.fsync(f.fileno())
    p.chmod(0o400)
    return sha(p)
def manifest(base,expected,n="FINAL.sha256"):
    f=base/n
    assert sha(f)==expected
    return dict((name,h) for h,name in (z.split() for z in f.read_text().splitlines()))
def scope():
    old=manifest(V,UPSTREAM)
    keys=["predictions.jsonl","prediction_lock.json","settlement.json","quality.json"]
    for key in keys:
        assert old[key]==sha(V/key)
    assert read(V/"prediction_lock.json")["pred"]==old["predictions.jsonl"]
    return dict(files={k:sha(P/k) for k in ["protocol.md","fuse.py"]},
                prior=UPSTREAM,inputs={k:old[k] for k in keys},carry=read(V/"settlement.json")["bound"])
def fuse(t,d):
    assert all(0<len(x)<=10 and len(x)==len(set(x)) for x in [t,d])
    weight=defaultdict(float)
    for a in (t,d):
        for i,j in enumerate(a,1):
            weight[j]+=1.0/(60+i)
    order=sorted(weight,key=lambda j:(-weight[j],j))
    cut=len(order)>10 and weight[order[9]]==weight[order[10]]
    novel=[j for j in d if j not in t]
    limited=t[:9]+novel[:1] if novel else t[:]
    return dict(T=t,D=d,R=order[:10],L=limited,novel=novel,tie=cut)
def test():
    a=list(range(1,11))
    assert fuse(a,a)["R"]==a and fuse(a,a)["L"]==a
    assert fuse(a,[2,3,4])["L"]==a
    assert fuse(a,[1,2,11,3,13])["L"]==a[:9]+[11]
    assert fuse(a[:7],[3,1,11])["L"]==a[:7]+[11]
    assert fuse(a,list(range(11,21)))["R"]==[1,11,2,12,3,13,4,14,5,15]
    assert fuse(a,a[:9]+[11])["tie"]
def process(live):
    test()
    ref=scope()
    if live:
        save("run_lock.json",dict(at=now(),scope=ref))
        for k in ref["files"]:
            (P/k).chmod(0o400)
    assert read(P/"run_lock.json")["scope"]==ref
    src=rows(V/"predictions.jsonl")
    assert len(src)==N
    out=[]
    z={"ids":Counter(),"strict":Counter()}
    for i,r in enumerate(src):
        assert r["i"]==i
        a=r["results"]
        y=dict(i=i)
        for k in z:
            x=fuse(a["T"][k],a["D"][k])
            assert x["L"][:9]==x["T"][:9]
            assert all(len(x[b])==len(set(x[b]))<=10 and set(x[b])<=set(x["T"]+x["D"]) for b in "LR")
            y[k]=x
            z[k].update(n=1,slots=len(x["novel"]),changed=int(x["L"]!=x["T"]),boundary=int(x["tie"]),
                 changed_R=int(x["R"]!=x["T"]),changed_set_R=int(set(x["R"])!=set(x["T"])),
                 shortD=int(len(x["D"])<10),shortT=int(len(x["T"])<10))
        out.append(y)
    if live:
        pred=save("lists.jsonl",out,True)
        save("list_lock.json",dict(at=now(),protocol=sha(P/"run_lock.json"),pred=pred,counts=z,api_fee=0))
    lock=read(P/"list_lock.json")
    assert lock["protocol"]==sha(P/"run_lock.json") and lock["counts"]==z
    assert lock["pred"]==sha(P/"lists.jsonl") and out==rows(P/"lists.jsonl")
    return out
if __name__=="__main__":
    assert sys.argv[1] in ("freeze","verify")
    process(sys.argv[1]=="freeze")
    print(now(),read(P/"list_lock.json"))
