"""Post-score exploration only: no new model calls and no changes to locked paths."""
from collections import Counter
import json
from depth import path
from assessment import load,stats,aggregate,K,P,seal,pack
from paired import bootstrap

def partial(v,k,tally):
    r=v["records"][k]
    if r["state"]=="ok":
        return v["rank"][k]
    assert r["state"]=="range"
    paid=json.loads(path(k,v["i"]).read_bytes())
    x=json.loads(paid["raw"])["top"]
    ds=v["candidates"][k]
    assert len(x)==len(set(x))==10
    ok=[ds[j-101] for j in x if 101<=j<101+len(ds)]
    tally["n_invalid"]+=1
    tally["invalid_ids"]+=len(x)-len(ok)
    tally["bad_first"]+=int(not (101<=x[0]<101+len(ds)))
    tally["bad_top3"]+=int(any(not (101<=j<101+len(ds)) for j in x[:3]))
    fill=list(dict.fromkeys([*ok,*v["rank"][0]]))[:10]
    assert len(fill)==len(set(fill))==10 and set(fill)<=set(ds)
    return fill

def early_rank(v,k):
    ids=v["rank"][k]
    return {f"hit_at_{j}":int(bool(v["gold"].intersection(ids[:j]))) for j in (1,3,10)}

def main():
    cases=load()
    n=len(cases)
    raw={k:[stats(v,f"Fixed{k}") for v in cases] for k in K}
    outcomes={}
    improved={}
    for k in K:
        tally=Counter()
        data=[]
        for v in cases:
            rank=partial(v,k,tally)
            u={**v,"rank":{**v["rank"],k:rank},"hit":{**v["hit"],k:set(rank)&v["gold"]}}
            row=stats(u,f"Fixed{k}")
            # invalid response count retained, but we no longer reject the entire list.
            row.pop("final_fallback")
            data.append(row)
        improved[k]=data
        dist=[b["recall"]-a["recall"] for a,b in zip(raw[k],data)]
        outcomes[k]=dict(issues=tally,metrics=aggregate(data),gains=sum(x>0 for x in dist),
                         losses=sum(x<0 for x in dist))
    assert sum(row["issues"]["n_invalid"] for row in outcomes.values())==326
    relative={k:dict(sum((Counter(early_rank(v,k)) for v in cases),Counter())) for k in (0,*K)}
    effects={}
    for left,right in ((10,20),(20,30),(30,50)):
        z=Counter()
        for v in cases:
            if v["depth"]["Agent"]<right:
                continue
            old=set(v["candidates"][left])
            new=set(v["candidates"][right])
            a,b=v["hit"][left],v["hit"][right]
            assert old<=new and a<=old and b<=new
            z["n"]+=1
            z["new_candidates"]+=len(new-old)
            z["new_labels_in_pool"]+=len((new-old)&v["gold"])
            z["hit_from_new"]+=len((b-a)-old)
            z["hit_from_prior"]+=len((b-a)&old)
            z["lost"]+=len(a-b)
            z["exposed_again"]+=len(new)
        effects[f"{left}-{right}"]=dict(z)
    assert sum(z["hit_from_new"]+z["hit_from_prior"]-z["lost"] for z in effects.values())==sum(
        len(v["hit"][v["depth"]["Agent"]])-len(v["hit"][10]) for v in cases)
    # A two-step diagnostic: jump directly to the largest pool unless FULL at 10.
    skip=[]
    for j,v in enumerate(cases):
        row=raw[10][j].copy()
        if v["records"][10]["flag"]!="FULL":
            row=raw[50][j].copy()
            for tag in ("calls","tokens","inputs","outputs","cached","cny","ms","invalid"):
                row[tag]+=raw[10][j][tag]
        skip.append(row)
    def diff(x,y):
        return bootstrap([a["recall"]-b["recall"] for a,b in zip(x,y,strict=True)])
    fusion=[stats(v,"F") for v in cases]
    scenario=dict(tag="post_hoc",partial=outcomes,rank_hits=relative,expansion=effects,
                  skip=aggregate(skip),paired_recall={"partial50_minus_raw50":diff(improved[50],raw[50]),
                  "raw50_minus_F":diff(raw[50],fusion),"raw10_minus_F":diff(raw[10],fusion),
                  "skip_minus_raw50":diff(skip,raw[50])})
    seal(P/"explore.json",pack(scenario))
    print(relative,effects)
    for k,part in outcomes.items():
        print(k,part["issues"],part["metrics"]["recall"],part["gains"],part["losses"])
    print(scenario["skip"],scenario["paired_recall"])

if __name__=="__main__":
    main()
