"""Metrics for all frozen one-pass policies. Old path billed cumulatively."""
from collections import Counter,defaultdict
from statistics import mean
from itertools import combinations
from prepare import P,K,SEED,checked,pack,digest,seal,json
from controller_run import preaudit
from match import load
import random
import csv,io
import math
MATCH="6dde3e4ce826ea5cd985e14f4aa70aff7012d22800d272a885745bbf8edb5fc2"
NAMES=["Rule","CostOnly","Scores","Overlap","Full","Budget58","Budget68","Budget88"]

def tables():
    _,dec=load()
    x,out=preaudit()
    match=json.loads(checked(P/"matched.json",MATCH))
    assert match["code"]==digest(P/"match.py")
    draws=checked(P/"controls.bin",match["samples"])
    n=len(out)
    assert len(draws)==match["draws"]*n
    ids={"Fixed"+str(k):[j]*n for j,k in enumerate(K)}
    ids.update({m:[d[m] for d in dec] for m in NAMES})
    ids["OldSteps"]=[v["old"] for v in out]
    ids["Random"]=list(draws[:n])
    rows={}
    for name,levels in ids.items():
        items=[]
        for d,v,j in zip(dec,out,levels,strict=True):
            assert v["i"]==d["i"]
            a=v["actions"]
            r=a[j].copy()
            used=a[:j+1] if name=="OldSteps" else [a[j]]
            r["calls"]=len(used)
            for tag in ("tokens","ms","price","invalid"):
                r[tag]=sum(z[tag] for z in used)
            r["depth"]=K[j]
            h=set(r["hit"])
            f=set(a[-1]["hit"])
            r.update(hits=len(h),gain=len(h-f),lost=len(f-h),loss_q=int(bool(f-h)),
                     drop_zero=int(bool(f) and not h),new_zero_recovered=int(bool(h) and not f),
                     improve=int(len(h)>len(f)),worse=int(len(h)<len(f)))
            items.append(r)
        rows[name]=items
    assert sum(v["tokens"] for v in rows["Full"])==match["target"]
    assert sum(v["tokens"] for v in rows["Random"])==match["first"]
    return x,out,rows,draws

def describe(items):
    z={}
    for key in ("recall","ndcg","original","ms","depth"):
        z[key]=round(mean(r[key] for r in items),9)
    for key in ("tokens","hits","gain","lost","loss_q","drop_zero","new_zero_recovered","improve",
                "worse","complete","first","calls","invalid"):
        z[key]=sum(r[key] for r in items)
    z["p95ms"]=sorted(r["ms"] for r in items)[math.ceil(.95*len(items))-1]
    z["price"]=round(sum(r["price"] for r in items),7)
    return z

def interpolation(rows,target,limit=None):
    options=[]
    names=["Fixed"+str(k) for k in K]
    for a,b in combinations(names,2):
        if limit and (a,b)!=limit:
            continue
        x,y=rows[a],rows[b]
        ca,cb=(sum(e["tokens"] for e in r) for r in (x,y))
        if ca>target:
            continue
        p=min((target-ca)/(cb-ca),1.0)
        z=[(1-p)*l["recall"]+p*h["recall"] for l,h in zip(x,y)]
        options.append((mean(z),a,b,p,z))
    m,a,b,p,z=max(options)
    return dict(low=a,high=b,fraction=p,recall=m),z

def main():
    x,obs,rows,draws=tables()
    n=len(obs)
    metrics={name:describe(t) for name,t in rows.items()}
    ref=metrics["Fixed50"]
    for name,s in metrics.items():
        s["save"]=round(1-s["tokens"]/ref["tokens"],9)
        s["delta"]=round(s["recall"]-ref["recall"],9)
        assert s["hits"]==ref["hits"]+s["gain"]-s["lost"]
        print(name,s["recall"],s["delta"],s["save"],s["tokens"],s["hits"],s["drop_zero"])
    draws_scores=[]
    for pos in range(0,len(draws),n):
        seq=draws[pos:pos+n]
        draws_scores.append(sum(o["actions"][j]["recall"] for o,j in zip(obs,seq))/n)
    assert abs(draws_scores[0]-metrics["Random"]["recall"])<1e-8
    draws_scores.sort()
    null=dict(mean=mean(draws_scores),p025=draws_scores[12],p975=draws_scores[487],
              ge=sum(s>=metrics["Full"]["recall"]-1e-12 for s in draws_scores))
    mixtures={m:interpolation(rows,metrics[m]["tokens"])[0] for m in NAMES}
    mixtures["linear30_50"]=interpolation(rows,metrics["Full"]["tokens"],("Fixed30","Fixed50"))[0]
    print("references",null,mixtures["Full"])
    group={}
    for tag in ["single","multi",*[f"fold{i}" for i in range(5)],*[f"depth{k}" for k in K]]:
        jdx=[j for j,v in enumerate(x) if tag in (f"fold{v['fold']}","single" if obs[j]["n"]==1 else "multi",
              "depth"+str(rows["Full"][j]["depth"]))]
        tmp={m:describe([rows[m][j] for j in jdx]) for m in ("Full","Fixed50","Random","CostOnly")}
        a,b=tmp["Full"],tmp["Fixed50"]
        group[tag]=dict(n=len(jdx),recall={m:c["recall"] for m,c in tmp.items()},
                        saves=1-a["tokens"]/b["tokens"],wins=a["improve"],losses=a["worse"],
                        drop_zero=a["drop_zero"],gain=a["gain"],lost=a["lost"])
    buff=io.StringIO()
    writer=csv.writer(buff,lineterminator="\n")
    writer.writerow(["qid","group","fold","labels","k","tokens","fixed50_tokens","recall","fixed50","original",
                     "wins","losses","lost_all","random_k","naive_k"])
    for j,v in enumerate(x):
        a,b=rows["Full"][j],rows["Fixed50"][j]
        writer.writerow([v["i"],v["group"],v["fold"],obs[j]["n"],a["depth"],a["tokens"],b["tokens"],
             a["recall"],b["recall"],a["original"],a["gain"],a["lost"],a["drop_zero"],
             rows["Random"][j]["depth"],rows["CostOnly"][j]["depth"]])
    seal(P/"per_query.csv",buff.getvalue().encode())
    seal(P/"summary.json",pack(metrics))
    seal(P/"slices.json",pack(group))
    seal(P/"references.json",pack(dict(random=null,mixtures=mixtures)))
if __name__=="__main__":
    main()
