"""Cluster bootstrap of frozen OOF contrasts. Conditions on model and routes."""
from collections import defaultdict
from measure import tables,interpolation,SEED,random,P,pack,seal,json
from statistics import mean

def main():
    x,obs,rows,draws=tables()
    n=len(x)
    a=rows["Full"]
    b=rows["Fixed50"]
    mix,z=interpolation(rows,sum(t["tokens"] for t in a))
    changes={m:[v["recall"]-w["recall"] for v,w in zip(a,rows[m])]
             for m in ("Fixed50","CostOnly","Random","Scores","Overlap","Fixed30","OldSteps","Rule")}
    changes["Mixture"]=[v["recall"]-w for v,w in zip(a,z)]
    changes["repair"]=[v["recall"]-v["original"] for v in a]
    changes["ndcg"]=[v["ndcg"]-w["ndcg"] for v,w in zip(a,b)]
    changes["Budget88_vs_50"]=[v["recall"]-w["recall"] for v,w in zip(rows["Budget88"],b)]
    groups=defaultdict(list)
    for j,v in enumerate(x):
        groups[v["group"]].append(j)
    def grouped(y):
        return [sum(y[j] for j in g) for g in groups.values()]
    N=len(groups)
    sizes=[len(g) for g in groups.values()]
    delta={m:grouped(u) for m,u in changes.items()}
    spend=grouped([v["tokens"] for v in a])
    base=grouped([v["tokens"] for v in b])
    rng=random.Random(SEED)
    trial={m:[] for m in changes}
    trial["saved"]=[]
    for rep in range(10000):
        r=rng.choices(range(N),k=N)
        den=sum(map(sizes.__getitem__,r))
        for m,values in delta.items():
            trial[m].append(sum(map(values.__getitem__,r))/den)
        trial["saved"].append(1-sum(map(spend.__getitem__,r))/sum(map(base.__getitem__,r)))
    out={}
    for m,values in trial.items():
        values.sort()
        point=1-sum(spend)/sum(base) if m=="saved" else mean(changes[m])
        out[m]=[round(v,9) for v in (point,values[249],values[9749])]
    gates=dict(point=out["Fixed50"][0]>=-.01 and out["saved"][0]>=.2,
               lower=out["Fixed50"][1]>=-.01 and out["saved"][1]>=.2)
    print(out,gates)
    seal(P/"intervals.json",pack(dict(clusters=N,n=n,seed=SEED,repeats=10000,contrasts=out,threshold=gates)))

if __name__=="__main__":
    main()
