"""Paired uncertainty, prechosen cost match, single-shot alternative and routing audit."""
import random
import math
from statistics import mean
from assessment import load,stats,FIXED,K,P,seal,pack,json

def bootstrap(x):
    rng=random.Random(20261213)
    b=sorted(sum(rng.choices(x,k=len(x)))/len(x) for j in range(10000)) if any(x) else [0.]*10000
    return [round(mean(x),9),round(b[249],9),round(b[9749],9),sum(v>1e-12 for v in x),sum(v< -1e-12 for v in x)]

def main():
    cases=load()
    config=json.loads((P/"routing.json").read_bytes())
    keys=[*FIXED,"Rule","Random","Agent","F"]
    scores={m:[stats(v,m) for v in cases] for m in keys}
    rec=[[scores[m][j]["recall"] for m in FIXED] for j in range(len(cases))]
    random_paths=(P/"random_paths.bin").read_bytes()
    assert len(random_paths)==1000*len(rec)
    empirical=[]
    for start in range(0,len(random_paths),len(rec)):
        path=random_paths[start:start+len(rec)]
        empirical.append(sum(r[k] for r,k in zip(rec,path))/len(rec))
    idx=config["random_id"]
    assert abs(empirical[idx]-mean(d["recall"] for d in scores["Random"]))<1e-9
    empirical.sort()
    agent=mean(d["recall"] for d in scores["Agent"])
    null=dict(mean=mean(empirical),pct025=empirical[24],pct975=empirical[974],
              above_equal=sum(x>=agent-1e-12 for x in empirical))
    lo,hi,p=config["mixture"]
    blend=[{tag:a[tag]*(1-p)+b[tag]*p for tag in ("recall","tokens","cny","ndcg")}
           for a,b in zip(scores[f"Fixed{lo}"],scores[f"Fixed{hi}"])]
    mix_mean={tag:mean(v[tag] for v in blend) for tag in blend[0]}
    paired={}
    for other in ("Random","Rule",*FIXED,"Blend","F"):
        alt=blend if other=="Blend" else scores[other]
        paired[other]=bootstrap([a["recall"]-b["recall"] for a,b in zip(scores["Agent"],alt)])
        print("Agent minus",other,paired[other],flush=True)
    paired["ndcg_random"]=bootstrap([a["ndcg"]-b["ndcg"] for a,b in zip(scores["Agent"],scores["Random"])])
    fixed_deltas={}
    for x,y in ((20,10),(30,20),(50,30),(50,10)):
        fixed_deltas[f"{x}-{y}"]=bootstrap([a["recall"]-b["recall"] for a,b in zip(scores[f"Fixed{x}"],scores[f"Fixed{y}"])])
    print("reference",null,mix_mean)
    seal(P/"contrasts.json",pack(dict(agent_minus=paired,fixed=fixed_deltas,
         random_distribution=null,mixture=mix_mean)))
if __name__=="__main__":
    main()
