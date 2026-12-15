"""Independent replay: rebuild the four candidate sets and map raw aliases without importing the client."""
from pathlib import Path
from collections import Counter,defaultdict
import math
import json
import hashlib
import csv
import random

root=Path(__file__).resolve().parent
base=root.parent
B=(10,20,30,50)
def raw(p):
    return json.loads(p.read_bytes())
def verify():
    source={}
    for sub in ("pilot100","rest1135"):
        for row in map(json.loads,(base/"runs"/sub/"initial.jsonl").open()):
            i=row["id"]
            assert i not in source
            source[i]=tuple([d for d,s in row[side]] for side in ("q","r"))
    routes=list(map(json.loads,(root/"routes.jsonl").open()))
    assert len(routes)==len(source)==len({x["i"] for x in routes})==1235
    outcomes={}
    totals=Counter()
    paths={}
    for rt in routes:
        i=rt["i"]
        left,right=source[i]
        r1={d:j for j,d in enumerate(left[:100],1)}
        r2={d:j for j,d in enumerate(right[:100],1)}
        def rr(d):
            return (1/(60+r1[d]) if d in r1 else 0)+(1/(60+r2[d]) if d in r2 else 0)
        f=sorted(set(r1).union(r2),key=lambda d:(-rr(d),d))[:10]
        store={0:dict(docs=f)}
        stop=rule=None
        for k in B:
            P=set(f).union(left[:k],right[:k])
            aliases=sorted(P,key=lambda d:hashlib.sha256(("depth:20261213:%s:%s"%(i,d)).encode()).digest())
            r=raw(root/"receipts"/f"k{k}_{i}.json")
            if r.get("status")=="ok":
                try:
                    obj=json.loads(r["raw"])
                    candidate=obj["top"]
                    valid=(isinstance(candidate,list) and len(candidate)==min(10,len(P)) and
                           all(type(t)==int and t in range(101,101+len(P)) for t in candidate)
                           and len(set(candidate))==len(candidate))
                except Exception:
                    valid=False
            else:
                valid=False
            docs=[aliases[t-101] for t in candidate] if valid else f
            sign=obj.get("signal") if valid else None
            if stop is None and sign=="FULL":
                stop=k
            if rule is None and len(set(left[:k]).intersection(right[:k]))*5>=k*3 and set(left[:3])&set(right[:3]):
                rule=k
            usage=r.get("usage",{})
            toks=usage.get("prompt_tokens",0)+usage.get("completion_tokens",0)
            store[k]=dict(docs=docs,tokens=toks,cap=P,valid=valid)
            totals["receipts"]+=1
            totals["invalid"]+=not valid
        assert rt["agent"]==(stop or 50) and rt["rule"]==(rule or 50)
        paths[i]=rt
        outcomes[i]=store
    assert len(list((root/"receipts").glob("*.sent")))==len(list((root/"receipts").glob("*.json")))==totals["receipts"]==4940
    cfg=raw(root/"routing.json")
    assert Counter(r["agent"] for r in routes)==Counter(r["random"] for r in routes)
    rng=random.Random(20261213)
    for _ in range(cfg["random_id"]+1):
        levels=[v["agent"] for v in routes]
        rng.shuffle(levels)
    assert levels==[v["random"] for v in routes]
    for k in B:
        for v in map(json.loads,(root/f"rank{k}.jsonl").open()):
            assert v["ds"]==outcomes[v["i"]][k]["docs"]
            totals["checked_ranks"]+=1
    assert totals["checked_ranks"]==4940

    labels=defaultdict(set)
    for row in (base/"data/qrels.train.tsv").read_text().splitlines():
        i,_,d,y=map(int,row.split())
        assert y==1
        labels[i].add(d)
    assert labels.keys()==source.keys()
    scores=defaultdict(Counter)
    for i,rank in outcomes.items():
        g=labels[i]
        r=paths[i]
        methods={"F":0,**{f"Fixed{k}":k for k in B},"Agent":r["agent"],"Rule":r["rule"],"Random":r["random"]}
        best=max(B,key=lambda k:len(set(rank[k]["docs"])&g))
        methods["BestObserved"]=best
        for name,k in methods.items():
            s=scores[name]
            d=rank[k]["docs"]
            hits=g.intersection(d)
            s["recall"]+=len(hits)/len(g)
            s["ndcg"]+=sum(1/math.log2(2+d.index(t)) for t in hits)/sum(1/math.log2(2+j) for j in range(min(10,len(g))))
            s["hits"]+=len(hits)
            s["complete"]+=hits==g
            s["gain_10"]+=len(hits-set(rank[10]["docs"]))
            s["loss_10"]+=len((g&set(rank[10]["docs"]))-hits)
            if name!="BestObserved":
                seq=[b for b in B if b<=k] if name in ("Agent","Random") else ([k] if k else [])
                s["tokens"]+=sum(rank[b]["tokens"] for b in seq)
                s["calls"]+=len(seq)
    expected=raw(root/"metrics.json")
    for m,c in scores.items():
        for k,v in c.items():
            if k in ("recall","ndcg"):
                v/=len(source)
            assert abs(expected[m][k]-v)<1e-8,(m,k,v)
    totals["policies"]=len(scores)
    totals["route_checks"]=len(paths)
    totals["distinct_train"]=len(source)
    totals["labels"]=sum(len(t) for t in labels.values())
    totals["agent_tokens"]=scores["Agent"]["tokens"]
    totals["random_tokens"]=scores["Random"]["tokens"]
    print("verified",dict(totals))
    saved=(json.dumps(dict(totals),sort_keys=True)+"\n").encode()
    p=root/"audit.json"
    if p.exists():
        assert p.read_bytes()==saved
    else:
        p.write_bytes(saved)
if __name__=="__main__":
    verify()
