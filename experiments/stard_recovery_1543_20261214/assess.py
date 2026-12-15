"""Scoring requires the joint, label-free prediction manifest. No API calls."""
from seal import *
from math import fsum
import math,random,gzip
import evaluate as metrics
import paired

def evidence():
    pins()
    z=read("pred_lock.json")
    assert z["frozen"]==filehash(P/"predictions.jsonl") and z["receipts"]==raw_sha()
    for n,h in z["script"].items():
        assert filehash(P/n)==h,n
    x=list(records(P/"predictions.jsonl"))
    assert [v["i"] for v in x]==list(range(N))
    return x

def intervals(queries,cols):
    # All contrasts use exactly the same V1.0 group draws; omit zero contributions.
    groups=paired.clusters(queries)
    assert len(groups)==1536
    n=len(groups)
    rng=random.Random(paired.SEED)
    sparse={c:[(i,t) for i,r in enumerate(groups) if (t:=fsum(d[j] for j in r))] for c,d in cols.items()}
    samples={c:[] for c in cols}
    multi=[(i,len(r)-1) for i,r in enumerate(groups) if len(r)>1]
    for _ in range(paired.REPS):
        cnt=[0]*n
        for j in rng.choices(range(n),k=n):
            cnt[j]+=1
        size=n+sum(cnt[i]*t for i,t in multi)
        for c,v in sparse.items():
            samples[c].append(fsum(cnt[i]*s for i,s in v)/size)
    def bounds(arr):
        arr.sort()
        def f(p):
            j,t=divmod((len(arr)-1)*p,1)
            return arr[int(j)]*(1-t)+arr[int(j)+1]*t
        return [f(.025),f(.975)]
    return {c:bounds(t) for c,t in samples.items()}

def stats(before,after,labels):
    rec=Counter()
    dif=[]
    for oldids,newids,ref in zip(before,after,labels,strict=True):
        delta=len(newids)-len(oldids)
        rec["win" if delta>0 else "loss" if delta<0 else "tie"]+=1
        rec["rescue"]+=int(bool(newids) and not oldids)
        rec["lost"]+=int(bool(oldids) and not newids)
        rec["plus"]+=len(newids-oldids)
        rec["minus"]+=len(oldids-newids)
        rec["fullup"]+=int(oldids!=ref and newids==ref)
        rec["fulldown"]+=int(oldids==ref and newids!=ref)
        dif.append(delta/len(ref))
    return dict(pairs=rec,delta=fsum(dif)/N),dif

def possibilities(hits,g):
    totals=Counter()
    oracle=0.
    for i,ref in enumerate(g):
        vals={s:len(hits[s][i]) for s in hits}
        a=[vals[s] for s in CODES]
        best=max(a)
        diff=min(a)!=best
        totals["varied"]+=diff
        totals["improvable"]+=best>vals["K"]
        totals["risk"]+=min(a)<vals["K"]
        totals["unique"]+=a.count(best)==1
        oracle+=best/len(ref)
        for s in "KDTQE":
            totals[s+"_best"]+=vals[s]==best
            totals[s+"_best_varied"]+=diff and vals[s]==best
        if a.count(best)==1:
            totals[CODES[a.index(best)]+"_only"]+=1
    return dict(count=totals,upper=oracle/N)

def score(recovered=None):
    if recovered is None:
        pred=evidence()
        base=metrics.loaded("base")
        small=metrics.loaded("B2_20")
        vs=fill(dataset())
    else:
        pred,base,small,vs=recovered
    prefix="final_" if recovered is not None else ""
    g,queries=metrics.gold()
    m=list(map(len,g))
    names=list(pred[0]["p"])
    direct={"O":[base[i]["s"]["O"] for i in range(N)],"R":[base[i]["s"]["R"] for i in range(N)],
          "F":[base[i]["s"]["F"] for i in range(N)],"M":[small[i]["s"]["B2_20"] for i in range(N)]}
    ranks={s:[v["p"][s]["ids"] for v in pred] for s in names}
    strict={s:[v["p"][s]["strict"] for v in pred] for s in names}
    combined={**direct,**ranks}
    cases={s:{k:[metrics.score(ds,r,k) for ds,r in zip(seqs,g,strict=True)] for k in (1,3,5,10)}
           for s,seqs in combined.items()}
    table={s:{k:metrics.metric(arr,m) for k,arr in vals.items()} for s,vals in cases.items()}
    strict5={s:{k:metrics.metric([metrics.score(a,r,k) for a,r in zip(seq,g)],m) for k in (5,10)} for s,seq in strict.items()}
    for s in ("KM" if recovered is None else ""):
        d="50" if s=="K" else "20"
        assert table[s][5]==prior.read("scores_b2_"+d+".json")["scores"]["B2_"+d]["table"]["5"]
    totals=Counter()
    for v in vs:
        totals[v["act"]["Q"]+v["act"]["E"]]+=1
    pools={"K":[set(v["c"]["50"]) for v in vs],"T":[set(v["extra"]) for v in vs],
           "D":[set(v["c"]["200"]) for v in vs]}
    for name in names:
        if name in "QE":
            pools[name]=[pools[v["act"][name]][i] for i,v in enumerate(vs)]
        elif name=="H":
            pools[name]=pools["K"]
    bounds={}
    strata={}
    for s,sets in pools.items():
        a=[len(x&y) for x,y in zip(sets,g)]
        bounds[s]=dict(size=sum(map(len,sets))/N,coverage=fsum(t/b for t,b in zip(a,m))/N,
                    zero=a.count(0),links=sum(a),upper5=metrics.bound(a,m,5),upper10=metrics.bound(a,m,10))
        strata[s]={}
        for tag,cond in [("multi",lambda j:j>1),("single",lambda j:j==1)]:
            ids=[i for i,n in enumerate(m) if cond(n)]
            strata[s][tag]={k:metrics.metric([cases[s][k][i] for i in ids],[m[i] for i in ids]) for k in (5,10)}
    comp={}
    oracle={}
    changes={}
    columns={}
    for k in (5,10):
        hits={s:[set(seq[:k])&r for seq,r in zip(ranks[s],g)] for s in ranks}
        oracle[k]=possibilities(hits,g)
        for p in ("EQ","EK","ED","ET","DK","TK","HK","QK","QD"):
            new,old=p
            if new not in hits:
                continue
            comp.setdefault(p,{})[k],columns[p,k]=stats(hits[old],hits[new],g)
        group={}
        for s in names:
            a=Counter()
            for i,r in enumerate(g):
                before,after=hits["K"][i],hits[s][i]
                extra=after-before
                a["pool_out"]+=len(extra-pools["K"][i])
                a["pool_in"]+=len(extra&pools["K"][i])
                a["newly_pooled"]+=len((pools[s][i]-pools["K"][i])&r)
                if not before and after:
                    a["rescue_out" if not (r&pools["K"][i]) else "rescue_in"]+=1
                a["only_new_if_displaced"]+=bool(extra and before-after)
            group[s]=a
        changes[k]=group
    ci=intervals(queries,columns)
    for (p,k),c in ci.items():
        comp[p][k]["ci"]=c
    manifest=filehash(P/("network_done.json" if recovered is not None else "pred_lock.json"))
    save(prefix+"quality.json",dict(when=now(),manifest=manifest,metrics=table,strict=strict5))
    save(prefix+"effects.json",dict(when=now(),contrasts=comp,groups=1536,reps=paired.REPS,seed=paired.SEED))
    save(prefix+"mechanism.json",dict(when=now(),oracle=oracle,decisions=totals,bounds=bounds,changes=changes,sub=strata))
    print("Scored",now(),table["E"][10],comp["EQ"],flush=True)

if __name__=="__main__":
    score()
