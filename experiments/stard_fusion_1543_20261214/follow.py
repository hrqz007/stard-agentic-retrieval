"""Post-lock comparisons against the pre-existing baselines."""
from protect import *
from measure import references
from math import isclose,fsum

def collect(arm):
    xs,h=protected()
    for v,r in zip(xs,h,strict=True):
        for key in ("ids","strict"):
            v[key]["H"]=r[key]
    if arm=="H":
        return xs,"TRL","protect_done.json"
    assert arm=="A"
    final=read(P/"judge_done.json")
    assert final["pred"]==sha(P/"actions.jsonl")
    for v,t in zip(xs,rows(P/"actions.jsonl"),strict=True):
        assert t["i"]==v["i"]
        for key in ("ids","strict"):
            v[key]["A"]=t[key]
    return xs,"TRLH","judge_done.json"

def score(arm):
    xs,against,seal=collect(arm)
    base,g,qs=references()
    m=base.metrics
    lengths=list(map(len,g))
    result={}
    tests={}
    cols={}
    splits={}
    mode=Counter()
    for field in ("ids","strict"):
        table={}
        target=[r[field][arm] for r in xs]
        for k in (1,3,5,10):
            vals=[m.score(a,r,k) for a,r in zip(target,g)]
            table[k]=m.metric(vals,lengths)
            if k in (5,10):
                for name in against:
                    col=field+"_"+name+str(k)
                    a=[set(v[field][name][:k])&y for v,y in zip(xs,g)]
                    b=[set(t[:k])&y for t,y in zip(target,g)]
                    tests[col],cols[col]=base.stats(a,b,g)
                    if name=="T" and k==5:
                        assert not any(cols[col])
                if field=="ids":
                    for kind in ("single","multi"):
                        idx=[i for i,j in enumerate(lengths) if (j==1)==(kind=="single")]
                        splits.setdefault(kind,{})[k]=m.metric([vals[i] for i in idx],[lengths[i] for i in idx])
        result[field]=table
    for i,(v,y) in enumerate(zip(xs,g)):
        x=v["ids"]
        t,d,a=[set(x[s]) for s in ("T","D",arm)]
        assert x[arm][:5]==x["T"][:5] and len(a)==10 and a<=(t|d)
        mode.update(changed_order=int(x[arm]!=x["T"]),changed_members=int(a!=t),same_R=int(a==set(x["R"])),
            swaps=len(a-t),gain=len(y&(a-t)),loss=len(y&(t-a)),lost_shared=len((t&d&y)-a),
            kept_T_only=len((t-d)&a&y),unused_D=len((d-t)&(y-a)))
        if arm=="A":
            assert x[arm][:9]==x["T"][:9]
            if len((d-t)&y):
                mode["possible"]+=1
                if a==t:
                    mode["passed"]+=1
                elif not (a-t)&y:
                    mode["wrong_choice"]+=1
                else:
                    mode["added_right"]+=1
    ci=base.intervals(qs,cols)
    for col,w in tests.items():
        w["ci"]=ci[col]
    data=dict(at=now(),code=sha(P/"follow.py"),lock=sha(P/seal),arm=arm,
              metrics=result,tests=tests,sub=splits,movement=mode)
    save(arm+"_effects.json",data)
    print(arm,now(),result["ids"][10],mode,tests["ids_T10"],tests["ids_R10"])

if __name__=="__main__":
    score(sys.argv[1])
