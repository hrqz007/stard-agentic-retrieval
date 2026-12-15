"""Evaluate the token-balanced supplement without changing the original control."""
from collections import Counter
from statistics import mean
from assessment import load,stats,aggregate,K,P,pack,seal,json,LOCK
from depth import checked,digest
from paired import bootstrap

def main():
    meta=json.loads(checked(P/"matched.json","329a70f4e52232d0bfc2a403376a15674be456a80315aa499ee5049cab33e809"))
    assert meta["original"]==LOCK and digest(P/"cost_match.py")==meta["code"]
    data=checked(P/"matched.bin",meta["paths"])
    cases=load()
    n=len(cases)
    assert len(data)==n*meta["trials"] and meta["choice"]=="first"
    observed=[stats(v,"Agent") for v in cases]
    target=sum(a["tokens"] for a in observed)
    assert target==meta["target"]
    depths=Counter(K.index(v["depth"]["Agent"]) for v in cases)
    scores=[[len(v["hit"][k])/len(v["gold"]) for k in K] for v in cases]
    prices=[[sum(sum(v["records"][k]["usage"][:2]) for k in K if k<=b) for b in K] for v in cases]
    gaps=[]
    empirical=[]
    for off in range(0,len(data),n):
        path=data[off:off+n]
        assert Counter(path)==depths
        tokens=sum(u[k] for u,k in zip(prices,path,strict=True))
        gaps.append(abs(target-tokens))
        empirical.append(sum(u[k] for u,k in zip(scores,path,strict=True))/n)
    assert max(gaps)==meta["max_gap"]<=target*meta["tolerance"]
    for v,b in zip(cases,data[:n],strict=True):
        v["depth"]["Random"]=K[b]
    ref=[stats(v,"Random") for v in cases]
    control=aggregate(ref)
    assert control["tokens"]==meta["first"] and control["calls"]==sum(a["calls"] for a in observed)
    assert abs(control["recall"]-empirical[0])<1e-8
    empirical.sort()
    agent=mean(a["recall"] for a in observed)
    out=dict(metrics=control,distribution=dict(mean=mean(empirical),pct025=empirical[12],pct975=empirical[487],
              ge_agent=sum(v>=agent-1e-12 for v in empirical),trials=len(empirical)),
              agent_minus=bootstrap([a["recall"]-b["recall"] for a,b in zip(observed,ref,strict=True)]))
    seal(P/"supplement.json",pack(out))
    print(out)

if __name__=="__main__":
    main()
