"""Join references only after sealing E15. No network/model actions."""
from run import P,U,V,sha,read,rows,save,now,N,pinned,Counter
from math import fsum,isclose
from collections import defaultdict
def sealed():
    done=read(P/"done.json")
    assert done["lock"]==sha(P/"input_lock.json") and done["pred"]==sha(P/"sealed.jsonl")
    cfg=read(P/"input_lock.json")
    assert cfg["scope"]["code"]==pinned() and cfg["mapping"]==sha(P/"choices.jsonl")
    assert cfg["scope"]["upstream"]==sha(U/"FINAL.sha256")
    assert done["bill"]["total"]<cfg["upper"]<=199
    import fuse
    hist=fuse.manifest(U,cfg["scope"]["upstream"])
    for n in ("metrics.json","A_effects.json","H_effects.json","measure.py","follow.py"):
        assert sha(U/n)==hist[n]
    pre=rows(U/"lists.jsonl")
    a=rows(U/"actions.jsonl")
    h=rows(U/"protected.jsonl")
    result=rows(P/"sealed.jsonl")
    assert len(result)==N
    for i,(x,y,z,w) in enumerate(zip(pre,a,h,result,strict=True)):
        assert x["i"]==y["i"]==z["i"]==w["i"]==i
        x["reason14"]=y["reason"]
        x["reason15"]=w["why"]
        for k in ("ids","strict"):
            v=x[k]
            v.update(A=y[k],H=z[k],J=w[k])
            assert v["J"][:9]==v["T"][:9] and len(v["J"])==len(set(v["J"]))==10
            assert set(v["J"])<=set(v["T"]+v["D"])
    return pre

def structure(xs,g):
    by=defaultdict(Counter)
    effects=defaultdict(list)
    transitions=defaultdict(Counter)
    extra=defaultdict(Counter)
    for i,(v,y) in enumerate(zip(xs,g,strict=True)):
        x=v["ids"]
        t,d,a,b=[set(x[s]) for s in "TDAJ"]
        assert (b!=t)==(v["reason15"]=="swap")
        assert (a!=t)==(v["reason14"]=="swap")
        opportunity=(d-t)&y
        category=("both_kept" if a==t==b else "start_swap" if a==t else "stop_swap" if b==t
                  else "same_swap" if a==b else "other_swap")
        r=by[category]
        new,old=len(y&b),len(y&a)
        r["win" if new>old else "loss" if new<old else "tie"]+=1
        r.update(n=1,plus=len((b-a)&y),minus=len((a-b)&y))
        effects[category].append((new-old)/len(y))
        transitions[v["reason14"]][v["reason15"]]+=1
        for kind in ("all",v["reason15"]):
            extra[kind].update(n=1,eligible=bool(d-t),opportunity=bool(opportunity),
                missed_by_keep=int(bool(opportunity) and t==b),
                missed_by_choice=int(bool(opportunity) and t!=b and not opportunity&b),
                added=len((b-t)&y),lost=len((t-b)&y),lost_shared=len((t-b)&y&d),
                improved=int(len(b&y)>len(t&y)),worse=int(len(b&y)<len(t&y)),
                rescued=int(not y&t and bool(y&b)),unchanged_set=int(b==t))
    for k,z in by.items():
        z["contribution"]=fsum(effects[k])/N
    return dict(changes=by,reasons=transitions,opportunities=extra)
def score():
    xs=sealed()
    from importlib.util import spec_from_file_location,module_from_spec
    spec=spec_from_file_location("fusion14_measure",U/"measure.py")
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    references=mod.references
    base,g,qs=references()
    m=base.metrics
    lens=list(map(len,g))
    result={}
    sub={}
    pair={}
    vec={}
    for k0 in ("ids","strict"):
        prev=read(U/"metrics.json")[k0]
        for s in "HA":
            prev[s]=read(U/(s+"_effects.json"))["metrics"][k0]
        table={}
        for s in "DTRLHAJ":
            table[s]={}
            for k in ((1,3,5,10) if k0=="ids" else (5,10)):
                vals=[m.score(x[k0][s],r,k) for x,r in zip(xs,g)]
                w=m.metric(vals,lens)
                table[s][k]=w
                if s!="J":
                    assert prev[s][str(k)]==w
                if k==10 and k0=="ids":
                    for t in ("single","multi"):
                        ix=[i for i,n in enumerate(lens) if (n==1)==(t=="single")]
                        sub.setdefault(t,{})[s]=m.metric([vals[i] for i in ix],[lens[i] for i in ix])
        assert table["T"][5]==table["J"][5]
        for k in (5,10):
            sets={s:[set(x[k0][s][:k])&r for x,r in zip(xs,g)] for s in table}
            for s in "ALTHR":
                name=k0+"_"+s+str(k)
                pair[name],vec[name]=base.stats(sets[s],sets["J"],g)
                assert isclose(pair[name]["delta"],table["J"][k]["recall"]-table[s][k]["recall"],abs_tol=1e-12)
        result[k0]=table
    ci=base.intervals(qs,vec)
    for name in pair:
        pair[name]["ci"]=ci[name]
    groups=structure(xs,g)
    assert isclose(fsum(x["contribution"] for x in groups["changes"].values()),pair["ids_A10"]["delta"],abs_tol=1e-12)
    assert groups["opportunities"]["all"]["opportunity"]==146
    hashes={n:save(n+".json",obj) for n,obj in (("metrics",result),("strata",sub),("pairs",pair),("changes",groups))}
    save("evaluation.json",dict(at=now(),n=N,m=sum(lens),score=sha(P/"evaluate15.py"),
              source=sha(P/"done.json"),artifacts=hashes,groups=1536,reps=10000,seed=20261214))
    print(now(),result["ids"]["J"][10],pair["ids_A10"],pair["ids_L10"],pair["ids_H10"])
if __name__=="__main__":
    score()
