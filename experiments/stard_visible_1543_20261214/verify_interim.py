"""Independent read-only recomputation for the completed nonthinking arms."""
from pathlib import Path
import json,hashlib,gzip,math
from collections import Counter
from datetime import datetime

P=Path(__file__).resolve().parent
V=P.parent/"stard_failure_1543_20261214"
def rows(p):
    with p.open() as f:
        yield from map(json.loads,f)

def h(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def verify():
    assert __debug__
    assert h(V/"BASELINE.sha256")=="e4c88d61b65d2c539af966be9f43265805bcc31765247bf3ff85dd6fd931d6fe"
    files={n:f for f,n in [x.split() for x in (V/"BASELINE.sha256").read_text().splitlines()]}
    for n in ("cases.jsonl","targets.jsonl","prefix.jsonl"):
        assert files[n]==h(V/n)
    assert h(P/"scope.json")=="89f86accbd522c16319ff9968ad66384000d5d73b32b53c9a18c32f0353ba730"
    assert h(P/"pools.jsonl")=="2b7f65b82fb325c9db515869d566b097350e63e6d7ab50088c27a3540ed67dd0"
    refs={r["qid"]:r for r in rows(V/"cases.jsonl")}
    pools={r["i"]:r["c"] for r in rows(P/"pools.jsonl")}
    first={r["i"]:r for r in rows(V/"prefix.jsonl")}
    assert refs.keys()==pools.keys()==first.keys()==set(range(1543))
    labels={i:set(r["doc_ids"]) for i,r in refs.items()}
    assert sum(map(len,labels.values()))==2717
    for i,pool in pools.items():
        for d,ids in pool.items():
            assert len(set(ids))==len(ids)
            assert len(labels[i].intersection(ids))==refs[i]["h"][d]
            if int(d)<=200:
                r=first[i]
                assert set(ids)==set(r["a"][:int(d)]+r["b"][:int(d)]+r["f"])
    collected={}
    count=0
    receipts=Counter()
    totals={}
    for slot in ("base","B2_20","B2_50"):
        f=P/f"pred_{slot}.jsonl"
        seal=P/f"seal_{slot}.json"
        details=P/f"detail_{slot}.json.gz"
        spec=json.loads(seal.read_bytes())
        res=json.loads((P/f"scores_{slot.lower()}.json").read_bytes())
        assert res["seal"]==h(seal) and spec["predictions"]==h(f) and h(details)==res["detail"]
        assert all(h(P/n)==v for n,v in spec["code"].items())
        pred={r["i"]:r for r in rows(f)}
        assert pred.keys()==refs.keys()
        hits=json.loads(gzip.decompress(details.read_bytes()))
        assert len(hits)==1543
        for i,z in pred.items():
            if slot=="base":
                assert z["s"]["F"]==first[i]["f"]==z["s"]["F100"]
            else:
                assert set(z["s"][slot])<=set(pools[i][slot.split("_")[1]])
                if z["origin"]=="new":
                    f=P/"calls"/f"{slot}_{i}.json"
                    assert f.with_suffix(".sent").exists()
                    receipts[slot+"_"+json.loads(f.read_bytes())["status"]]+=1
        for name,s in res["scores"].items():
            pos={}
            for i,z in pred.items():
                ar=z["s"][name]
                assert len(ar)==len(set(ar))<=10
                pos[i]=sorted(ar.index(d)+1 for d in labels[i] if d in ar)
            collected[name]=pos
            for k,t in s["table"].items():
                k=int(k)
                acc=Counter()
                for i,x in pos.items():
                    y=[j for j in x if j<=k]
                    m=len(labels[i])
                    acc["hit"]+=bool(y)
                    acc["full"]+=len(y)==m
                    acc["links"]+=len(y)
                    acc["recall"]+=len(y)/m/1543
                    acc["mrr"]+=(1/y[0] if y else 0)/1543
                    acc["ndcg"]+=sum(1/math.log(1+j) for j in y)/sum(1/math.log(2+j) for j in range(min(k,m)))/1543
                    if name in ("F","B2_20","B2_50"):
                        assert hits[i][:3]==[i,[sum(u<=kk for u in x) for kk in (1,3,5,10)],x]
                assert t["n"]==1543 and all(abs(acc[j]-t[j])<1e-10 for j in acc)
                count+=1
                if k==5 and name in ("F","B2_20","B2_50"):
                    d=s["against_pool"]
                    zero={i for i,x in pos.items() if not x or x[0]>5}
                    a=sum(refs[i]["h"][d]==0 for i in zero)
                    why=s["diagnosis"]["5"]
                    assert a==why["questions"]["empty_pool"] and len(zero)-a==why["questions"]["empty_order"]
                    assert sum(why["links"])+t["links"]==2717
                    totals[name]=[a,len(zero)-a]
        for other,z in res["comparisons"].items():
            for k,c in z.items():
                delta=0
                for i,g in labels.items():
                    a,b=[sum(j<=int(k) for j in collected[n][i]) for n in (slot,other)]
                    delta+=(a-b)/len(g)/1543
                assert abs(delta-c["interval"]["delta"])<1e-10
    assert sum(receipts.values())==len(list((P/"calls").glob("*.sent")))==616
    doc=dict(stamp=datetime.now().astimezone().isoformat(),tables=count,questions=len(refs),receipts=receipts,
             zero=totals,script=h(Path(__file__)),ok=True)
    with (P/"checked_interim.json").open("x") as f:
        print(json.dumps(doc,sort_keys=True),file=f)
    print(doc)

if __name__=="__main__":
    verify()
