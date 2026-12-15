"""Paired intervals conditional on the locked controller, planner and ranking outputs."""
from evaluate import evaluate,P,PAIRS,seal,pack,mean,random,defaultdict
def main():
    rows,_=evaluate()
    groups=defaultdict(list)
    for i,z in enumerate(rows):
        groups[z["group"]].append(i)
    n=len(groups)
    assert n==1230
    def fold(values):
        return [sum(values[i] for i in ids) for ids in groups.values()]
    deltas={}
    for a,b in PAIRS:
        deltas[a+"_"+b]=[r["items"][a]["recall"]-r["items"][b]["recall"] for r in rows]
    for a,b in [("Joint","Dual"),("Agent","Joint")]:
        for metric in ("ndcg","ceiling","strict"):
            deltas[a+"_"+b+"_"+metric]=[r["items"][a][metric]-r["items"][b][metric] for r in rows]
    agg={k:fold(v) for k,v in deltas.items()}
    spend={m:fold([r["items"][m]["tokens"] for r in rows]) for m in ("Large","Joint","Agent")}
    sizes=[len(v) for v in groups.values()]
    trial={k:[] for k in [*agg,"save_Joint","save_Agent"]}
    rng=random.Random(20261213)
    for _ in range(10000):
        ids=rng.choices(range(n),k=n)
        den=sum(map(sizes.__getitem__,ids))
        for tag,x in agg.items():
            trial[tag].append(sum(map(x.__getitem__,ids))/den)
        c={m:sum(map(x.__getitem__,ids)) for m,x in spend.items()}
        for m in ("Joint","Agent"):
            trial["save_"+m].append(1-c[m]/c["Large"])
    point={k:mean(v) for k,v in deltas.items()}
    for m in ("Joint","Agent"):
        point["save_"+m]=1-sum(spend[m])/sum(spend["Large"])
    output={}
    for name,v in trial.items():
        v.sort()
        output[name]=[round(x,10) for x in (point[name],v[249],v[9749])]
    gates={m:point["save_"+m]>=.20 and point[m+"_Large"]>=-.01 for m in ("Joint","Agent")}
    seal(P/"intervals.json",pack(dict(clusters=n,draws=10000,seed=20261213,contrast=output,engineering=gates)))
    print(output,gates)
if __name__=="__main__":
    main()
