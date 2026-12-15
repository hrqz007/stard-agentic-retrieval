"""Evaluate frozen predictions only. No web calls or route changes."""
from retrieve import *
from math import fsum

def offline():
    z=read("prediction_lock.json")
    assert z["pred"]==filehash(P/"predictions.jsonl") and z["code"]==sealdb() and z["n"]==N
    assert all(filehash(P/n)==h for n,h in z["artifacts"].items())
    assert all(trail(s)==read(s+"_done.json")["calls"] for s in "PCAB")
    assert bill()==z["ledger"] and bill()["total"]<cap()
    check()
    plans,ds=identities()
    vs=initial()
    ss=rows("search.jsonl")
    pp=rows("predictions.jsonl")
    assert len(pp)==N
    assert all(i==v["i"]==x["i"]==q["i"]==d["i"]==a["i"]
        for i,(v,x,q,d,a) in enumerate(zip(vs,pp,ss,ds,plans,strict=True)))
    return plans,ds,vs,ss,[x["results"] for x in pp]

def ratio(a,b):
    return a/b if b else None
def classify(ref,hit,d,idx):
    z={s:dict(zero=0,partial=0,full=0) for s in ("yes","no","unknown")}
    for i in idx:
        z[d[i]["risk"]]["full" if ref[i]==hit[i] else "partial" if hit[i] else "zero"]+=1
    tot={s:sum(x.values()) for s,x in z.items()}
    n=sum(tot.values())
    miss={s:tot[s]-x["full"] for s,x in z.items()}
    m=sum(miss.values())
    pr=ratio(miss["yes"],tot["yes"])
    return dict(n=n,table=z,missing=miss,actual=m,base=m/n,yes=tot["yes"]/n,unknown=tot["unknown"]/n,
        decided=1-tot["unknown"]/n,precision=pr,recall=ratio(miss["yes"],m),
        lift=pr-m/n if pr is not None else None,negative_miss=ratio(miss["no"],tot["no"]))
def diagnostics(plans,ds,g,window,pool):
    summary={}
    for name,hit in (("window",window),("pool",pool)):
        summary[name]=classify(g,hit,ds,range(N))
        summary[name+"_le5"]=classify(g,hit,ds,[i for i,r in enumerate(g) if len(r)<=5])
    checks=[t for d in ds for t in d["checks"]]
    summary["validation"]=dict(raw=Counter(t["raw"] for t in checks),post=Counter(t["state"] for t in checks),
        quoted=sum(len(t["cites"]) for t in checks),issue_fail=sum(t["quote_fail"] for t in checks),
        anchor_checks=sum(len(t["anchors"]) for a in plans for t in a["items"]),
        duplicate=sum(len(a["duplicates"]) for a in plans),fallback=sum(d["t"]=="W0" for d in ds),
        causes=Counter(d["why"] for d in ds if d["t"]=="W0"),
        switch=Counter(d["why"] for d in ds if d["branch"]=="switch"),
        issues=Counter(len(t["items"]) for t in plans))
    return summary

def recoveries(g,c,hits,ss,k):
    out={}
    for s,key in zip("TAB","gab"):
        r=Counter()
        for i,ref in enumerate(g):
            old,new=hits["K"][i],hits[s][i]
            added=set(ss[i]["hit"][key]["ids"])-c[i]
            outer=ref-c[i]
            assert new<=c[i]|added and new&outer<=added&outer
            assert len(new-old)==len(new&outer)+len((new-old)&c[i])
            r.update(missing=len(ref-old),gained=len(new-old),lost=len(old-new),original=len(old),
                     outer=len(outer),in_pool=len(outer&added),outside=len(new&outer),inside=len((new-old)&c[i]))
        out[s]=dict(n=r,gain=ratio(r["gained"],r["missing"]),loss=ratio(r["lost"],r["original"]),
                    into_pool=ratio(r["in_pool"],r["outer"]),into_top=ratio(r["outside"],r["outer"]))
    return out

def branches(g,c,H,pp,ss,ds,k,dv,base):
    cats=["same" if a["a"]==a["b"] else d["branch"] for a,d in zip(ss,ds)]
    result={}
    for tag in ("same","switch","allD","uncertain","invalid","all"):
        ix=[i for i,v in enumerate(cats) if v==tag or tag=="all"]
        old,new=H["A"],H["B"]
        st,vec=base.stats([old[i] for i in ix],[new[i] for i in ix],[g[i] for i in ix])
        st.update(n=len(ix),mean=ratio(fsum(vec),len(ix)))
        signals=Counter()
        for i in ix:
            a,b=pp[i]["A"]["ids"][:k],pp[i]["B"]["ids"][:k]
            u,v,w=ss[i]["changes"]
            assert w or a==b
            gains,loss=new[i]-old[i],old[i]-new[i]
            signals.update(words=u,terms=v,pool=w,rank=a!=b,members=set(a)!=set(b),
                           outside=len(gains-c[i]),inside=len(gains&c[i]),
                           loss_outside=len(loss-c[i]),loss_inside=len(loss&c[i]),
                           new_only=len(gains-(c[i]|set(ss[i]["hit"]["a"]["ids"]))),
                           old_only=len(loss-(c[i]|set(ss[i]["hit"]["b"]["ids"]))))
        st["movement"]=signals
        result[tag]=st
    assert result["same"]["delta"]==0
    assert abs(fsum(x["delta"] for t,x in result.items() if t!="all")-fsum(dv)/N)<1e-12
    return result

def evaluate():
    plans,ds,vs,ss,pp=offline()
    import assess as base
    m=base.metrics
    assert base.paired.REPS==10000 and base.paired.SEED==20261214
    g,queries=m.gold()
    lengths=list(map(len,g))
    c=[set(v["c"]["50"]) for v in vs]
    prev=core.read("final_quality.json")
    report={}
    by={}
    gains={}
    cols={}
    contrasts={}
    extra={}
    change={}
    for key in ("ids","strict"):
        scores={}
        for s in ("KTDQEABS" if key=="ids" else "KTABS"):
            scores[s]={}
            for k in ([1,3,5,10] if key=="ids" else [5,10]):
                v=[m.score(p[s][key],ref,k) for p,ref in zip(pp,g)]
                scores[s][k]=m.metric(v,lengths)
                if s in "KTDQE":
                    assert scores[s][k]==prev["metrics" if key=="ids" else "strict"][s][str(k)],(s,k)
                if k>=5 and s in "KTAB" and key=="ids":
                    bands={"single":[j==1 for j in lengths],"multi":[j>1 for j in lengths],
                        "one":[len(t["items"])==1 for t in plans],"choice":[len(t["items"])>1 for t in plans],
                        "invalid":[not t["items"] for t in plans]}
                    for a,idx in bands.items():
                        ii=[i for i,o in enumerate(idx) if o]
                        if ii:
                            by.setdefault(a,{}).setdefault(s,{})[k]=m.metric([v[i] for i in ii],[lengths[i] for i in ii])
        report[key]=scores
        for k in (5,10):
            hits={s:[set(p[s][key][:k])&r for p,r in zip(pp,g,strict=True)] for s in scores}
            for pair in ("BA BT AT BK AK TK BD BE BQ BS SA".split() if key=="ids" else ["BA","BT"]):
                a,b=pair
                name=("" if key=="ids" else "strict")+pair+str(k)
                contrasts[name],cols[name]=base.stats(hits[b],hits[a],g)
                assert abs(contrasts[name]["delta"]-(scores[a][k]["recall"]-scores[b][k]["recall"]))<1e-12
            if key!="ids":
                continue
            if k==5:
                extra=diagnostics(plans,ds,g,hits["K"],[ref&cc for ref,cc in zip(g,c)])
            dv=cols["BA"+str(k)]
            assert all(abs(x-y-z)<1e-12 for x,y,z in zip(dv,cols["BS"+str(k)],cols["SA"+str(k)]))
            change[k]=branches(g,c,hits,pp,ss,ds,k,dv,base)
            assert abs(change[k]["switch"]["delta"]-contrasts["BS"+str(k)]["delta"])<1e-12
            gains[k]=recoveries(g,c,hits,ss,k)
    ci=base.intervals(queries,cols)
    for name,row in contrasts.items():
        row["ci"]=ci[name]
    hashes={}
    for name,obj in [("quality",report),("strata",by),("pairs",contrasts),("movement",change),
                     ("recovery",gains),("diagnosis",extra)]:
        hashes[name]=save(name+".json",obj)
    save("evaluation.json",dict(when=now(),sealed=filehash(P/"prediction_lock.json"),analysis=filehash(P/"score.py"),
        groups=1536,seed=base.paired.SEED,reps=base.paired.REPS,outputs=hashes))
    print("evaluated",now(),contrasts["BA10"],contrasts["BT10"],flush=True)

if __name__=="__main__":
    evaluate()
