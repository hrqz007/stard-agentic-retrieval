"""Paired training diagnostics; one primary contrast only."""
import random
from statistics import mean
from math import comb
from score import load,extract,SETTINGS,HERE,write_once,encode

def paired(d):
    rng=random.Random(20261213)
    n=len(d)
    b=sorted(sum(rng.choices(d,k=n))/n for _ in range(10000))
    return [n,round(mean(d),9),round(b[249],9),round(b[9749],9),
            sum(v>0 for v in d),sum(v<0 for v in d)]

def main():
    groups=load()
    out={}
    methods=("D3","F","O3","R3","RR_O","RR_R","Max","Sum","D5","Free3","All3","Margin3")
    for cfg in SETTINGS:
        group=groups[cfg]
        data=[{m:extract(v,m) for m in methods} for v in group]
        def contrast(a,b,metric,part=None):
            return paired([obs[a][metric]-obs[b][metric] for v,obs in zip(group,data)
                          if part is None or v["set"]==part])
        c,L=cfg
        out[f"{c}-{L}_recall"]=contrast("D3","F","recall")
        print("paired D3 minus F",cfg,out[f"{c}-{L}_recall"],flush=True)
        if cfg==SETTINGS[0]:
            out["ndcg"]=contrast("D3","F","ndcg")
            for m in methods[2:]:
                out["recall_vs_"+m]=contrast("D3",m,"recall")
            for m in ("RR_R","Max","Free3"):
                out["harm_vs_"+m]=contrast("D3",m,"harm")
            for name in ("pilot100","rest1135"):
                out[name]=contrast("D3","F","recall",name)
            # Exact sign test concerns frequency of improvements, not magnitude.
            positive,negative=out["60-100_recall"][-2:]
            n=positive+negative
            out["sign_p"]=min(1,2*sum(comb(n,k) for k in range(min(positive,negative)+1))/2**n)
            print({k:out[k] for k in ("ndcg","recall_vs_RR_R","harm_vs_RR_R","pilot100","rest1135","sign_p")},flush=True)
    write_once(HERE/"contrasts.json",encode(out))

if __name__=="__main__":
    main()
