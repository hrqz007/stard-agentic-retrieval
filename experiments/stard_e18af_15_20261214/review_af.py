"""Post-hoc paired diagnostics. Only read sealed outputs; no new inference."""
from score_af import *

def review():
    frozen()
    historical=history()
    summary=read(ROOT/"summary.json")
    for name in ("orders","cases","sealed","flows"):
        assert summary[name]==sha(ROOT/(name+".json"))
    orders=read(ROOT/"orders.json")
    db=SafeLibrary()
    trace=[]
    errors=[]
    for i,o in zip(IDS,orders,strict=True):
        assert i==o["qid"]
        y={a:read(ROOT/f"{a}_{i}.json") for a in ARMS}
        for a,x in y.items():
            errors.extend([i,a,t["stage"],t["error"]] for t in x["log"] if t["error"])
        y.update({a:historical[a,i] for a in ("P","H")})
        for a,x in y.items():
            assert x["ranking"]==o[a]
        for d in o["labels"]:
            z=dict(qid=i,id=d,title=db.articles[d][0])
            z["rank"]={m:o[m].index(d)+1 if d in o[m] else 0 for m in NAMES}
            z["pool"]={a:("first" if d in x["mapping"][:x["initial"]] else
                         "added" if d in x["mapping"] else "absent") for a,x in y.items()}
            z["step"]=None
            if z["pool"]["F"]!="absent":
                key=doc(y["F"]["mapping"].index(d)+1)
                first=next(x for x in y["F"]["history"] if key in x.get("refs",[]))
                z["step"]=[first["turn"],first["tool"],first["refs"].index(key)+1]
                assert (first["turn"]==1)==(z["pool"]["F"]=="first")
            trace.append(z)
    assert len(trace)==28
    for a in POOL:
        assert sum(t["pool"][a]!="absent" for t in trace)==summary["pool"][a]["pool"]
        assert sum(t["pool"][a]=="added" for t in trace)==summary["pool"][a]["new"]
        assert sum(t["pool"][a]=="added" and bool(t["rank"][a]) for t in trace)==summary["pool"][a]["used"]
    sensitivity={}
    for key in summary["pairs"]:
        pair,k=key.split("@")
        a,b=pair.split("-")
        def value(o,m):
            return len(set(o[m][:int(k)])&set(o["labels"]))/len(o["labels"])
        diff=[value(t,a)-value(t,b) for t in orders]
        assert abs(fsum(diff)/15-(summary["metrics"][a][k]["macro"]-summary["metrics"][b][k]["macro"]))<1e-12
        loo={str(i):round(100*(fsum(diff)-d)/14,6) for i,d in zip(IDS,diff,strict=True)}
        sensitivity[key]=dict(diff_pp=round(100*fsum(diff)/15,6),low=min(loo.values()),high=max(loo.values()),
                              removed=loo if key=="F-P@10" else {})
    print("verified",export("review.json",dict(trace=trace,errors=errors,sensitivity=sensitivity)))
    print("corrections",errors,"main",sensitivity["F-P@10"])
    for t in trace:
        if t["pool"]["F"]=="added" or bool(t["rank"]["P"])!=bool(t["rank"]["F"]):
            print(t["qid"],t["id"],t["title"][:50],t["step"],t["rank"]["P"],t["rank"]["F"])
    print((ROOT/"review.json").stat().st_size)
if __name__=="__main__":
    review()
