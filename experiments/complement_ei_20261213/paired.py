"""Paired group bootstrap conditional on the fixed menus and API replies."""
from collections import defaultdict
from statistics import mean
import random
from measure import cases,P,pack,seal,METHODS

def main():
    rows,paid=cases()
    n=len(rows)
    groups=defaultdict(list)
    for j,r in enumerate(rows):
        groups[r["group"]].append(j)
    assert len(groups)==1230
    contrasts={}
    for ref in METHODS:
        if ref=="Dual":
            continue
        contrasts[ref]=[r["items"]["Dual"]["recall"]-r["items"][ref]["recall"] for r in rows]
    for first,other in [("Quota","RRF"),("Text","RRF"),("RRF","Base")]:
        contrasts[first+"-"+other]=[r["items"][first]["recall"]-r["items"][other]["recall"] for r in rows]
    for metric in ("ceiling","ndcg","some","strict"):
        contrasts[metric]=[r["items"]["Dual"][metric]-r["items"]["Base"][metric] for r in rows]
    def group(x):
        return [sum(x[j] for j in ids) for ids in groups.values()]
    sums={k:group(x) for k,x in contrasts.items()}
    costs={m:group([r["items"][m]["tokens"] for r in rows]) for m in ("Dual","Base","Large")}
    sizes=list(map(len,groups.values()))
    trials={k:[] for k in (*sums,"token_change","saved")}
    rng=random.Random(20261213)
    count=len(groups)
    for _ in range(10000):
        ids=rng.choices(range(count),k=count)
        den=sum(map(sizes.__getitem__,ids))
        for k,arr in sums.items():
            trials[k].append(sum(map(arr.__getitem__,ids))/den)
        paid_tokens={k:sum(map(arr.__getitem__,ids)) for k,arr in costs.items()}
        trials["token_change"].append(paid_tokens["Dual"]/paid_tokens["Base"]-1)
        trials["saved"].append(1-paid_tokens["Dual"]/paid_tokens["Large"])
    points={k:mean(vals) for k,vals in contrasts.items()}
    points["token_change"]=sum(costs["Dual"])/sum(costs["Base"])-1
    points["saved"]=1-sum(costs["Dual"])/sum(costs["Large"])
    out={}
    for name,d in trials.items():
        d.sort()
        out[name]=[round(a,9) for a in (points[name],d[249],d[9749])]
    gates=dict(primary=out["Base"][1]>0,versus_rrf=out["RRF"][1]>0,
               similar_cost=abs(points["token_change"])<=.02,
               previous=points["Large"]>=-.01 and points["saved"]>=.20)
    seal(P/"contrasts.json",pack(dict(n=n,groups=count,seed=20261213,reps=10000,
         contrasts=out,checks=gates)))
    print(out,gates)

if __name__=="__main__":
    main()
