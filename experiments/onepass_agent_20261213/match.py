"""Shuffle locked decisions and adjust with actual cost only. Do not optimize recall."""
import json,random
from collections import Counter
from prepare import P,SEED,checked,digest,seal,pack
CHECK="84dbee8069c2dfa06ce197fa42300d576f0c2a43e1dce227d3eb15f153205f78"
def load():
    meta=json.loads(checked(P/"locked.json",CHECK))
    for n,h in meta["files"].items():
        assert digest(P/n)==h
    data=json.loads((P/"paired.json").read_bytes())
    fees=[]
    q=[]
    for r in map(json.loads,checked(P/"outcomes.jsonl",data["outcomes.jsonl"]).splitlines()):
        fees.append([t["tokens"] for t in r["actions"]])
        q.append(r["i"])
    routes=list(map(json.loads,(P/"decisions.jsonl").open()))
    assert [d["i"] for d in routes]==q
    return fees,routes

def main():
    fees,routes=load()
    selected=[d["Full"] for d in routes]
    def cost(a):
        return sum(c[x] for c,x in zip(fees,a,strict=True))
    target=cost(selected)
    rng=random.Random(SEED+5)
    n=len(selected)
    paths=bytearray()
    gaps=[]
    counts=Counter(selected)
    swaps=[]
    for t in range(500):
        s=selected.copy()
        rng.shuffle(s)
        gap=target-cost(s)
        changes=0
        for j in range(50000):
            if abs(gap)<=.0002*target:
                break
            a,b=rng.randrange(n),rng.randrange(n)
            x,y=s[a],s[b]
            if x==y:
                continue
            delta=fees[a][y]+fees[b][x]-fees[a][x]-fees[b][y]
            if abs(gap-delta)<abs(gap):
                s[a],s[b]=y,x
                gap-=delta
                changes+=1
        assert Counter(s)==counts and gap==target-cost(s)
        gaps.append(abs(gap))
        swaps.append(changes)
        paths.extend(bytes(s))
    seal(P/"controls.bin",bytes(paths))
    cfg=dict(seed=SEED+5,draws=500,target=target,first=cost(paths[:n]),max_gap=max(gaps),
             mean_swaps=sum(swaps)/500,within=sum(g<=target*.0002 for g in gaps),used=0,
             code=digest(P/"match.py"),samples=digest(P/"controls.bin"))
    seal(P/"matched.json",pack(cfg))
    print(cfg,digest(P/"matched.json"))
if __name__=="__main__":
    main()
