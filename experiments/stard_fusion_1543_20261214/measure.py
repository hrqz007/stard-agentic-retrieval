"""Score the two sealed policies. Only the evaluator may open the references."""
from fuse import *
from math import fsum,isclose
from fractions import Fraction
prior=P.parent/"stard_recovery_1543_20261214"
def references():
    h=manifest(prior,"8c37b1d01a236565b41061a11c05a2b0a16159e7659a5792867101ecc7b0274e")
    assert sha(prior/"assess.py")==h["assess.py"]
    sys.path.insert(0,str(prior))
    import assess as base
    assert base.paired.SEED==20261214 and base.paired.REPS==10000
    g,qs=base.metrics.gold()
    assert len(g)==len(qs)==N and all(g) and sum(map(len,g))==2717
    return base,g,qs

def attribution(pred,g,field):
    z=Counter()
    meta=defaultdict(Counter)
    val=defaultdict(list)
    for i,(pair,G) in enumerate(zip(pred,g,strict=True)):
        x=pair[field]
        T,D,R,L=[set(x[b]) for b in "TDRL"]
        common=T&D&G
        dex=(D-T)&G
        tex=(T-D)&G
        k=len(G)
        z.update(donly=len(dex),tonly=len(tex),shared=len(common),miss=len(G-(D|T)),
            d_q=int(bool(dex)),t_q=int(bool(tex)),both_q=int(bool(dex and tex)),
            one_q=int(len(dex)==1),eligible=int(bool(x["novel"])),zero_saved_possible=int(not T&G and bool(dex)))
        val["union"].append(min(10,len((T|D)&G))/k)
        val["one"].append((len(T&G)+int(bool(dex and len(T&G)<10)))/k)
        val["slot"].append(max(len(T&G),len(set(x["T"][:9])&G)+int(bool(dex)))/k)
        for s,out in (("R",R),("L",L)):
            b=meta[s]
            b.update(from_D=len(out&dex),miss_D=len(dex-out),kept_T_only=len(tex&out),lost_T_only=len(tex-out),
                lost_shared=len(common-out),lost_any=len((T-out)&G),
                swap_out=len(T-out),swap_in=len(out-T),changed_members=int(T!=out),
                changed_order=int(x["T"]!=x[s]),only_order=int(T==out and x["T"]!=x[s]),
                top1_changed=int(x["T"][0]!=x[s][0]),top5_set=int(set(x["T"][:5])!=set(x[s][:5])),
                gain_from_zero=int(not T&G and bool(out&G)),both=int(bool((out-T)&G) and bool((T-out)&G)),
                both_miss=int(bool(out-T) and not (out-T)&G and not (T-out)&G))
        if x["tie"]:
            a=defaultdict(Fraction)
            for key in "TD":
                for j,d in enumerate(x[key],1):
                    a[d]+=Fraction(1,60+j)
            tie={d for d,v in a.items() if v==a[x["R"][-1]]}
            inside=len(tie&R)
            hit=len(tie&R&G)
            assert 0<inside<len(tie)
            lo=max(inside-len(tie-G),0)
            hi=min(inside,len(tie&G))
            z.update(ties=1,tie_changes=int(lo!=hi),tie_low=int(lo<hit),tie_high=int(hi>hit))
            val["tie_lo"].append((lo-hit)/k)
            val["tie_hi"].append((hi-hit)/k)
    assert z["donly"]+z["tonly"]+z["shared"]+z["miss"]==2717
    assert meta["R"]["lost_shared"]==0 and not meta["L"]["top5_set"]
    return dict(total=z,arms=meta,bounds={k:fsum(v)/N for k,v in val.items()})
def main():
    pred=process(False)
    base,g,qs=references()
    size=list(map(len,g))
    prev=read(V/"quality.json")
    metrics=base.metrics
    full={}
    strata={}
    columns={}
    tests={}
    attr={}
    for field in ("ids","strict"):
        output={s:[p[field][s] for p in pred] for s in "TDRL"}
        table={}
        for s,out in output.items():
            table[s]={}
            for k in ((1,3,5,10) if field=="ids" else (5,10)):
                vals=[metrics.score(r,y,k) for r,y in zip(out,g)]
                record=metrics.metric(vals,size)
                table[s][k]=record
                if s in "TD":
                    if s=="D" and field=="strict":
                        assert record==read(prior/"final_quality.json")["strict"]["D"][str(k)]
                    else:
                        assert record==prev[field][s][str(k)]
                if field=="ids" and k in (5,10):
                    for name,idx in [("single",[i for i,j in enumerate(size) if j==1]),("multi",[i for i,j in enumerate(size) if j>1])]:
                        strata.setdefault(name,{}).setdefault(s,{})[k]=metrics.metric([vals[i] for i in idx],[size[i] for i in idx])
        assert table["L"][5]==table["T"][5]
        full[field]=table
        attr[field]=attribution(pred,g,field)
        for k in (5,10):
            h={s:[set(a[:k])&y for a,y in zip(out,g)] for s,out in output.items()}
            for s,t in (["RT","LT","LR","DT","RD","LD"] if field=="ids" else ["RT","LT","LR"]):
                name=("" if field=="ids" else "strict")+s+t+str(k)
                tests[name],columns[name]=base.stats(h[t],h[s],g)
                assert isclose(tests[name]["delta"],table[s][k]["recall"]-table[t][k]["recall"],abs_tol=1e-12)
                if k==10 and t=="T" and s in "RL":
                    d=attr[field]["arms"][s]
                    a=tests[name]["pairs"]
                    assert (a["plus"],a["minus"])==(d["from_D"],d["lost_any"])
    ci=base.intervals(qs,columns)
    for s in tests:
        tests[s]["ci"]=ci[s]
    data={"metrics":full,"tests":tests,"parts":attr,"strata":strata}
    digests={s:save(s+".json",t) for s,t in data.items()}
    save("evaluation.json",dict(at=now(),code=sha(P/"measure.py"),prior=sha(prior/"assess.py"),
        lock=sha(P/"list_lock.json"),groups=1536,reps=10000,seed=20261214,outputs=digests))
    print({s:tests[s] for s in ("RT10","LT10","LR10","RT5")})
if __name__=="__main__":
    main()
