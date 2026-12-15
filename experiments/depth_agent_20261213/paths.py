"""Freeze all policy paths with observed token costs. No train qrels in this stage."""
import json
import random
import math
from collections import Counter
from depth import P,K,dataset,pin,path,cost,seal,pack,digest,sha,decode,old,make

def lexical(v):
    a,b=v["a"],v["b"]
    for k in K:
        if set(a[:3])&set(b[:3]) and len(set(a[:k])&set(b[:k]))>=0.6*k:
            return k
    return K[-1]

def main():
    cases=dataset()
    pin(cases)
    db=old.corpus()
    assert digest(P/"collect.py")==(P/"collector.sha256").read_text().strip()
    live={v["i"] for v in cases}
    costs={v["i"]:{} for v in cases}
    last={}
    stat=[]
    frozen={f:digest(P/f) for f in ("depth.py","collect.py","protocol.md","pinned.json","paths.py")}
    for k in K:
        meta=json.loads((P/f"step{k}.json").read_bytes())
        records=(P/f"rank{k}.jsonl").read_bytes()
        assert len(live)==meta["visited"] and sha(records)==meta["ranking"]
        data={r["i"]:r for r in map(json.loads,records.splitlines())}
        assert len(data)==len(cases)==1235
        hashes=[]
        expand=[]
        for v in cases:
            i=v["i"]
            rec=path(k,i)
            assert rec.with_suffix(".sent").is_file()
            paid=json.loads(rec.read_bytes())
            hashes.append(pack(paid))
            assert paid["payload"]==sha(pack(make(k,v,db)))
            ds,flag,status=decode(k,v,paid)
            row=data[i]
            assert (ds,flag,status)==(row["ds"],row["flag"],row["state"])
            assert len(ds)==len(set(ds))<=10 and set(ds)<=set(v["candidates"][k])
            assert cost(paid)==tuple(row["usage"])
            costs[i][k]=sum(row["usage"][:2])
            if i in live:
                if flag=="FULL" or k==K[-1]:
                    last[i]=k
                else:
                    expand.append(i)
        assert meta["raw"]==sha(b"".join(hashes))
        assert expand==meta["continue"]
        stat.append({a:b for a,b in meta.items() if a not in ("raw","ranking","continue")})
        live=set(expand)
        for f in (f"rank{k}.jsonl",f"step{k}.json"):
            frozen[f]=digest(P/f)
    assert not live and len(last)==1235
    ids=[v["i"] for v in cases]
    table=[[sum(costs[i][j] for j in K if j<=k) for k in K] for i in ids]
    levels=[K.index(last[i]) for i in ids]
    target=sum(t[idx] for t,idx in zip(table,levels))
    best=None
    rng=random.Random(20261213)
    assignments=bytearray()
    margins=[]
    for trial in range(1000):
        path_ids=levels.copy()
        rng.shuffle(path_ids)
        assignments.extend(bytes(path_ids))
        budget=sum(t[idx] for t,idx in zip(table,path_ids))
        margins.append(budget-target)
        entry=(abs(budget-target),trial,budget,path_ids)
        if best is None or entry<best:
            best=entry
    assert Counter(best[3])==Counter(levels)
    file=P/"random_paths.bin"
    seal(file,bytes(assignments))
    frozen[file.name]=digest(file)
    routes=[{"i":i,"batch":v["batch"],"agent":last[i],"rule":lexical(v),"random":K[j]}
            for i,v,j in zip(ids,cases,best[3])]
    seal(P/"routes.jsonl",b"".join(map(pack,routes)))
    frozen["routes.jsonl"]=digest(P/"routes.jsonl")

    fixed={k:sum(cs[k] for cs in costs.values()) for k in K}
    assert sorted(fixed.values())==list(fixed.values())
    lo=max(k for k in K if fixed[k]<=target)
    hi=next((k for k in K if fixed[k]>target),lo)
    p=(target-fixed[lo])/(fixed[hi]-fixed[lo]) if hi!=lo else 0.0
    config=dict(stage=stat,random_id=best[1],agent_tokens=target,matched_tokens=best[2],
                matched_ratio=best[2]/target,range_tokens=[min(margins)+target,max(margins)+target],
                fixed_tokens=fixed,mixture=[lo,hi,p],
                stops={m:dict(Counter(r[m] for r in routes)) for m in ("agent","rule","random")})
    print(config)
    seal(P/"routing.json",pack(config))
    frozen["routing.json"]=digest(P/"routing.json")
    seal(P/"frozen.json",pack(frozen))
    print("sealed",digest(P/"frozen.json"))
if __name__=="__main__":
    main()
