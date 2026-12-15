"""Supplementary path test, after primary budget gap exceeded 1%, before scoring.
Only token counts are used, never labels, semantics, predictions or measured effects.
"""
import random
import json
from collections import Counter
from depth import P,K,pack,seal,checked,digest

FROZEN="ba0619564e2fbb3f05dcc8e452645d700006e30b9061fcef996322aad5cf2f94"
frozen=json.loads(checked(P/"frozen.json",FROZEN))
routes=list(map(json.loads,checked(P/"routes.jsonl",frozen["routes.jsonl"]).splitlines()))
base=json.loads(checked(P/"routing.json",frozen["routing.json"]))
assert abs(base["matched_ratio"]-1)>.01
order=[r["i"] for r in routes]
ts={i:[0] for i in order}
for k in K:
    for i in order:
        rec=json.loads((P/"receipts"/f"k{k}_{i}.json").read_bytes())
        u=rec["usage"]
        ts[i].append(ts[i][-1]+u["prompt_tokens"]+u["completion_tokens"])
cost=[ts[i][1:] for i in order]
levels=[K.index(r["agent"]) for r in routes]
target=base["agent_tokens"]
def budget(path):
    return sum(s[k] for s,k in zip(cost,path))
assert budget(levels)==target
def sample(rng):
    a=levels.copy()
    rng.shuffle(a)
    gap=target-budget(a)
    swaps=0
    for j in range(50000):
        if abs(gap)/target<=.0001:
            break
        u=rng.randrange(len(a))
        v=rng.randrange(len(a))
        x,y=a[u],a[v]
        if x==y:
            continue
        delta=cost[u][y]+cost[v][x]-cost[u][x]-cost[v][y]
        if abs(gap-delta)<abs(gap):
            a[u],a[v]=y,x
            gap-=delta
            swaps+=1
    assert Counter(a)==Counter(levels) and target-gap==budget(a)
    return a,gap,swaps
rng=random.Random(20261214)
paths=bytearray()
gaps=[]
ns=[]
for j in range(500):
    a,g,n=sample(rng)
    paths.extend(bytes(a))
    gaps.append(g)
    ns.append(n)
meta=dict(stage="supplementary",original=FROZEN,seed=20261214,tolerance=.0001,trials=500,
          choice="first",target=target,first=target-gaps[0],max_gap=max(map(abs,gaps)),
          max_ratio=max(map(abs,gaps))/target,average_swaps=sum(ns)/len(ns))
seal(P/"matched.bin",bytes(paths))
meta.update(paths=digest(P/"matched.bin"),code=digest(P/"cost_match.py"))
seal(P/"matched.json",pack(meta))
print(meta)
print(digest(P/"matched.json"))
