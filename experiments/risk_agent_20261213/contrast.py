"""Paired query contrasts. The first comparison is the sole primary contrast."""
import random
from statistics import mean
from math import comb
from measure import load,observation,P,seal,pack

def contrast(d):
    n=len(d)
    pos=sum(x>1e-12 for x in d)
    neg=sum(x< -1e-12 for x in d)
    p=min(1,2*sum(comb(pos+neg,i) for i in range(min(pos,neg)+1))/2**(pos+neg))
    if pos+neg==0:
        return [0,0,0,0,0,1]
    rng=random.Random(20261213)
    draws=sorted(sum(rng.choices(d,k=n))/n for _ in range(10000))
    return [round(mean(d),9),round(draws[249],9),round(draws[9749],9),pos,neg,p]

def main():
    rows=load()
    table=[{m:observation(v,m) for m in v["policy"]} for v in rows]
    contrasts={}
    for a,b in (("Agent","One"),("Agent","Pair"),("Agent","Short"),("Agent","Free"),("Agent","F"),
                ("Agent","Direct"),("Direct","F"),("One","F"),("Direct","One"),("Direct","RR_R"),("One","D3")):
        measures=["recall","harm"]
        if (a,b) in (("Agent","One"),("Agent","Direct"),("Direct","F"),("One","F")):
            measures.append("ndcg")
        result={metric:contrast([r[a][metric]-r[b][metric] for r in table]) for metric in measures}
        contrasts[a+"-"+b]=result
        print(a,b,result["recall"],flush=True)
    seal(P/"contrasts.json",pack(contrasts))

if __name__=="__main__":
    main()
