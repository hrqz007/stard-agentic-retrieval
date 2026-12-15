"""Commit actions, identical-input cache provenance and unseen reranking jobs."""
from joint import (P,S,D,K,dataset,old,prior,payload,pack,seal,sha,digest,checked,previous,
                   json,METHODS,OLDMETHODS)
from agent import DESIGN,situations,decide,apply_choice,cost
from collections import Counter
import random
import hashlib
import itertools

SIX="5c1fedb38d04e20813f1ae05bbeaade8537fafbed25abaca672f58702a960e12"
FOUR="ba0619564e2fbb3f05dcc8e452645d700006e30b9061fcef996322aad5cf2f94"
def verify_archive(cases):
    meta=json.loads(checked(S/"received.json",SIX))
    cfg=json.loads(checked(S/"plan.json",meta["plan"]))
    sixjobs=list(map(json.loads,checked(S/"jobs.jsonl",cfg["files"]["jobs.jsonl"]).splitlines()))
    assert sha(b"".join((S/"receipts"/(j["hash"]+".json")).read_bytes() for j in sixjobs))==meta["receipts"]
    refs=json.loads(checked(D/"frozen.json",FOUR))
    for k in K:
        snap=json.loads(checked(D/f"step{k}.json",refs[f"step{k}.json"]))
        assert sha(b"".join(prior(k,v["i"]).read_bytes() for v in cases))==snap["raw"]

def historical(ref):
    return "six" if ref["k"] is None else str(ref["k"])

def make_matched(z,action,big,rng):
    if action["end"]!="exchange":
        return z["Joint"]
    pairs=list(itertools.product(z["incoming"],z["outgoing"]))
    add,remove=rng.choice(pairs)
    return apply_choice(z,add,remove,big)

def main():
    assert digest(P/"agent.py")== (P/"agent.sha256").read_text().strip()
    cases=dataset()
    db=old.corpus()
    verify_archive(cases)
    stats=Counter()
    jobs=[]
    rows=[]
    logs=[]
    seed=20261213
    rng=random.Random(seed)
    receipts=hashlib.sha256()
    costs=0.
    sources=Counter()
    for v,z,t in zip(cases,situations(),previous(),strict=True):
        i=v["i"]
        assert i==t["i"]==z["i"]
        params={m:t["maps"][m] for m in OLDMETHODS}
        action,calls=decide(z,v,db)
        stats[action["end"]]+=1
        stats["calls"]+=len(calls)
        stats["read"]+=int(len(calls)==2)
        for rec in calls:
            receipts.update(pack(rec))
            costs+=cost(rec)[3]
        matched=make_matched(z,action,v["candidates"][50],rng)
        menus={m:params[m]["ds"] for m in params}
        menus.update(Shared=z["Shared"],Joint=z["Joint"],Agent=action["docs"],Matched=matched)
        stats["matched_equal_swaps"]+=action["end"]=="exchange" and action["docs"]==matched
        stats["paired_options"]+=int(len(z["incoming"])*len(z["outgoing"])>1)
        assert set(menus)==set(METHODS)
        links={}
        cached={}
        for name,ref in t["maps"].items():
            cached.setdefault(ref["h"],historical(ref))
        for m in METHODS:
            ds=menus[m]
            allowed=set(ds)
            assert ds==[d for d in v["candidates"][50] if d in allowed]
            assert len(ds)==len(set(ds))==(len(v["candidates"][50]) if m=="Large" else z["n"])
            if m in ("Joint","Agent","Matched"):
                assert set(z["locked"])<=set(ds)
            if m=="Shared":
                assert set(z["mandatory"])<=set(ds)
            buf=payload(i,v["q"],ds,db)
            h=sha(buf)
            if m in params:
                assert params[m]["h"]==h
                where=historical(params[m])
            elif h in cached:
                where=cached[h]
            else:
                jobs.append(dict(i=i,ds=ds,hash=h))
                cached[h]=where="new"
            sources[m+":"+where]+=1
            links[m]=dict(h=h,src=where,ds=ds)
        rows.append(dict(i=i,fold=z["fold"],group=z["group"],k=z["k"],links=links))
        logs.append(dict(i=i,end=action["end"],trace=action["trace"],calls=len(calls)))
    assert len(jobs)==len({j["hash"] for j in jobs})
    assert len(list((P/"agent_calls").glob("*.json")))==len(list((P/"agent_calls").glob("*.sent")))==stats["calls"]
    assert stats["calls"]==stats["keep"]+stats["exchange"]+stats["fallback"]+stats["read"]
    for f,data in (("routes",rows),("traces",logs),("jobs",jobs)):
        seal(P/(f+".jsonl"),b"".join(map(pack,data)))
    files=["design.json","situations.jsonl","joint.py","protocol.md","agent.py","commit_actions.py",
           "routes.jsonl","traces.jsonl","jobs.jsonl"]
    sealdata=dict(files={f:digest(P/f) for f in files},design=DESIGN,action_receipts=receipts.hexdigest(),
                  counts=stats,sources=sources,decision_cny=round(costs,7),jobs=len(jobs),seed=seed)
    seal(P/"frozen.json",pack(sealdata))
    print(dict(stats),len(jobs),round(costs,7),dict(sources))
    print(digest(P/"frozen.json"))
if __name__=="__main__":
    main()
