"""Offline independent reconstruction; no API function or decision code imported."""
from collections import defaultdict, Counter
from pathlib import Path
import csv
import json
import math
import hashlib

P=Path(__file__).resolve().parent
base=P.parent
def sha(b):
    return hashlib.sha256(b).hexdigest()
def get(path):
    return json.loads(path.read_bytes())
def cache(name,i):
    r=get(P/"receipts"/f"{name}_{i}.json")
    assert r["i"]==i and r["finish"]=="stop" and r["model"]=="deepseek-flash"
    return json.loads(r["raw"])

def put(f,b):
    if f.exists():
        assert f.read_bytes()==b
    else:
        f.write_bytes(b)

prior={}
for folder in ("pilot100","rest1135"):
    for line in (base/"runs"/folder/"initial.jsonl").open():
        obj=json.loads(line)
        prior[obj["id"]]=[[t[0] for t in obj[k]] for k in ("q","r")]
assert len(prior)==1235
logs={r["i"]:r for r in map(json.loads,(P/"decisions.jsonl").open())}
assert logs.keys()==prior.keys()
totals=Counter()
scores=defaultdict(Counter)
depth=defaultdict(Counter)
failed=[]
mismatches=[]
wasted=[]
reconstructed={}
for i,(a,b) in prior.items():
    # Rebuild O, R and F straight from the two raw BM25 lists.
    val={}
    for side in (a,b):
        for j,d in enumerate(side[:100]):
            val[d]=val.get(d,0.)+1/(j+61)
    f=sorted(val,key=lambda k:(-val[k],k))[:10]
    U=set(a[:10])|set(b[:10])|set(f)
    queue=sorted(U,key=lambda d:hashlib.sha256(("rank-v3:20261213:%d:%d"%(i,d)).encode()).digest())
    direct=f[:]
    if len(queue)>10:
        lst=cache("rank",i)["top"]
        if len(lst)!=10 or len(set(lst))!=10 or any(type(k)!=int or not 1<=k<=len(queue) for k in lst):
            failed.append(i)
        else:
            direct=[queue[k-1] for k in lst]
    inserted=[d for d in direct if d not in f]
    retired=[d for d in f if d not in direct]
    assert len(inserted)==len(retired)
    outcome={m:f[:] for m in ("One","Free","Pair","Short","Agent")}
    outcome.update(F=f,Direct=direct)
    if inserted:
        u,v=inserted[0],retired[-1]
        proposal=f.copy()
        proposal[proposal.index(v)]=u
        outcome["One"]=proposal
        if v not in a[:10]+b[:10]:
            for m in ("Free","Pair","Short","Agent"):
                outcome[m]=proposal
        else:
            chosen="A" if int(sha(("pair-v3:20261213:%d"%i).encode()),16)%2==0 else "B"
            short=cache("pair",i)
            final=short
            if short["read"]:
                totals["asked"]+=1
                if (P/"receipts"/f"read_{i}.json").is_file():
                    final=cache("read",i)
            if short["best"]==chosen==short["support"]:
                outcome["Short"]=proposal
            if final["best"]==chosen:
                outcome["Pair"]=proposal
                if final["support"]==chosen:
                    outcome["Agent"]=proposal
            totals["proposed_"+chosen]+=1
            totals["best_"+final["best"]]+=1
    for m,ds in outcome.items():
        assert logs[i]["policy"][m]==ds,(m,i)
    reconstructed[i]=outcome

# Only here join train annotations.
gold=defaultdict(set)
for rec in (base/"data/qrels.train.tsv").open():
    i,_,d,y=map(int,rec.split())
    assert y==1 and d not in gold[i]
    gold[i].add(d)
assert gold.keys()==prior.keys()
for i,x in reconstructed.items():
    a,b=prior[i]
    g=gold[i]
    f=set(x["F"])
    pool=set(a[:10]+b[:10])|f
    blind=pool&g
    if blind-set(x["Direct"]):
        mismatches.append([i,len(g),sorted(blind-set(x["Direct"])),i in failed])
    if len(g&set(x["One"]))>len(g&set(x["Agent"])):
        wasted.append([i,len(g),sorted((g&set(x["One"]))-set(x["Agent"]))])
    if i in failed:
        totals["invalid_extra"]+=len(blind-f)
    if x["Direct"]!=x["F"] and f&g:
        totals["at_risk_had_hit"]+=1
    if x["Direct"]!=x["F"] and set(x["Direct"])!=f and f&g:
        totals["at_risk_set_change"]+=1
    totals["all_labels"]+=len(g)
    totals["pool_labels"]+=len(blind)
    totals["empty_pool"]+=not bool(blind)
    totals["full_pool"]+=g<=pool
    for k in (10,20,30,50,100,200):
        allowed=f|set(a[:k]+b[:k])
        can=g&allowed
        depth[k]["labels"]+=len(can)
        depth[k]["possible"]+=min(len(can),10)/len(g)
        depth[k]["empty"]+=not bool(can)
        depth[k]["size"]+=len(allowed)
    for m,docs in x.items():
        s=scores[m]
        got=set(docs)&g
        s["recall"]+=len(got)/len(g)
        s["hits"]+=len(got)
        s["minus"]+=len((f&g)-got)
        s["plus"]+=len(got-f)
        s["ndcg"]+=sum(1/math.log2(2+docs.index(d)) for d in got)/sum(1/math.log2(2+j) for j in range(min(10,len(g))))
        s["complete"]+=got==g

expected=get(P/"metrics.json")
for m,s in scores.items():
    for k,y in s.items():
        if k in ("recall","ndcg"):
            y/=len(gold)
        assert abs(y-expected[m][k])<1e-8,(m,k)
for k,d in depth.items():
    d["possible"]=round(d["possible"]/len(gold),9)
    d["size"]=round(d["size"]/len(gold),3)
report=dict(rows=len(gold),checks=len(scores)*len(gold),counts=dict(totals),missed=mismatches,
            forgone=wasted,failed=sorted(failed),oracle_depth=depth)
print("verified",len(gold),len(scores)*len(gold),len(failed),"rejected",dict(totals))
print("missed and forgone",mismatches,wasted)
print("ceilings",dict(depth))
put(P/"audit.json",(json.dumps(report,sort_keys=True,separators=(",",":"))+"\n").encode())
