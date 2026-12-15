"""A second path to measure the sealed predictions and verify network completion."""
from foundation import *
import gzip

def journal():
    by=defaultdict(list)
    completion=[]
    for f in sorted(J.glob("*.json")):
        x=receipt(f)
        s,k=x["slot"].split("-")
        assert s in ("P","C","A","B") and f.with_suffix(".sent").exists()
        by[s,x["i"]].append((int(k),x))
    counts=Counter()
    for (s,i),arr in by.items():
        assert [t[0] for t in arr]==list(range(1,len(arr)+1))
        assert len(set(x["payload"] for _,x in arr))==1
        assert all(transport(x) for _,x in arr[:-1])
        z=arr[-1][1]
        assert not transport(z) and z["status"] in ("ok","ended_length") and z["model"]==old.MODEL
        counts[s]+=1
        if len(arr)>1:
            completion.append(dict(stage=s,i=i,before=[x["status"] for _,x in arr[:-1]],last=z["status"]))
    a=read("A_done.json")
    b=read("B_done.json")
    assert counts=={"P":N,"C":sum(bool(y["items"]) for y in rows("plans.jsonl")),"A":a["n"],"B":b["n"]}
    assert all(trail(s)==read(s+"_done.json")["calls"] for s in counts)
    z=read("prediction_lock.json")
    ledger=bill()
    assert ledger==z["ledger"] and ledger["count"]==len(by)+sum(len(x["before"]) for x in completion)
    assert 0<=read("lock.json")["before"]-z["cash"]<LIMIT-CARRY
    return dict(unique=len(by),roles=counts,recovered=completion,open=0,
        estimate=sum(ledger["spent"].values()),reserved=sum(ledger["held"].values()),
        observed_delta=round(read("lock.json")["before"]-z["cash"],2),carry=CARRY,
        cumulative=ledger["total"],remaining=100-ledger["total"])

def gold():
    root=B/"stard_failure_1543_20261214"
    manifest=root/"BASELINE.sha256"
    assert filehash(manifest)=="e4c88d61b65d2c539af966be9f43265805bcc31765247bf3ff85dd6fd931d6fe"
    h={n:k for k,n in (l.split() for l in manifest.read_text().splitlines())}
    assert h["cases.jsonl"]==filehash(root/"cases.jsonl")
    lab={x["qid"]:set(x["doc_ids"]) for x in records(root/"cases.jsonl")}
    assert set(lab)==set(range(1543)) and sum(map(len,lab.values()))==2717
    return lab
def near(a,b):
    assert abs(a-b)<1e-10,(a,b)
def crosscheck():
    pins()
    manifest=read("evaluation.json")
    assert manifest["sealed"]==filehash(P/"prediction_lock.json") and manifest["analysis"]==filehash(P/"score.py")
    assert all(filehash(P/(k+".json"))==h for k,h in manifest["outputs"].items())
    network=journal()
    assert read("prediction_lock.json")["pred"]==filehash(P/"predictions.jsonl")
    pred=rows("predictions.jsonl")
    g=gold()
    plans,dec,search=map(rows,("plans.jsonl","decisions.jsonl","search.jsonl"))
    previous=list(records(V/"complete.jsonl"))
    vs=initial()
    assert all(len(z)==N for z in (plans,dec,search,pred,previous,vs))
    table=read("quality.json")
    details=[]
    summary=defaultdict(Counter)
    reasons=defaultdict(Counter)
    for i,row in enumerate(pred):
        p=row["results"]
        q=search[i]
        a,d,o=plans[i],dec[i],previous[i]
        assert i==o["i"]==row["i"]==d["i"]==a["i"]==q["i"]==vs[i]["i"]
        assert all(p[n]==o["p"][n] for n in "KTDQE")
        states="".join(z["state"] for z in d["checks"])
        ids=[z["id"] for z in a["items"]]
        b=ids[0] if ids else "W0"
        t="W0"
        if states and "U" not in states:
            for sym in "NP":
                if sym in states:
                    t=ids[states.index(sym)]
                    break
        assert b==d["b"] and t==d["t"]
        assert d["risk"]==("yes" if t!="W0" else "no" if states and set(states)=={"D"} else "unknown")
        words={"W0":q["g"],**{z["id"]:z["w"] for z in a["items"]}}
        assert q["a"]==words[b] and q["b"]==words[t]
        assert p["S"]==p["T" if t=="W0" else "A"]
        if t=="W0":
            assert p["B"]==p["T"]
        if t==b:
            assert p["A"]==p["B"]
        pos=[]
        base=set(vs[i]["c"]["50"])
        pools={s:base|set(q["hit"][k]["ids"]) for s,k in zip("TAB","gab")}
        assert (pools["A"]!=pools["B"])==q["changes"][-1]
        for s in "KTAB":
            ds=p[s]["ids"]
            assert len(ds)==len(set(ds))==min(10,len(pools.get(s,base))) and set(ds)<=pools.get(s,base)
            reasons[s][p[s]["why"]]+=1
            pos.append([j for j,n in enumerate(ds,1) if n in g[i]])
        for field in table:
            for s,ks in table[field].items():
                for k in ks:
                    match=[j for j,n in enumerate(p[s][field][:int(k)],1) if n in g[i]]
                    z=summary[field,s,k]
                    den=sum(1/math.log2(2+j) for j in range(min(len(g[i]),int(k))))
                    z.update(n=1,hit=int(bool(match)),full=int(len(match)==len(g[i])),links=len(match),
                             recall=len(match)/len(g[i]),mrr=1/match[0] if match else 0,
                             ndcg=sum(1/math.log2(j+1) for j in match)/den)
        details.append([i,len(g[i]),len(g[i]-base),len(ids),b,t,d["why"],states,
                        "".join(p[s]["flag"][0] for s in "AB"),q["changes"][-1],*pos])
    for (field,s,k),z in summary.items():
        y=table[field][s][k]
        assert z.keys()==y.keys()
        for key,w in z.items():
            near(w/N if key in ("recall","ndcg","mrr") else w,y[key])
    for name,x in read("pairs.json").items():
        field="strict" if name.startswith("strict") else "ids"
        a,b,*num=name.removeprefix("strict")
        k=int("".join(num))
        r=Counter()
        diff=0
        for i,y in enumerate(pred):
            out=y["results"]
            new,oldv=[g[i].intersection(out[s][field][:k]) for s in (a,b)]
            h=len(new)-len(oldv)
            r["win" if h>0 else "loss" if h<0 else "tie"]+=1
            r.update(rescue=int(not oldv and bool(new)),lost=int(not new and bool(oldv)),
                     plus=len(new-oldv),minus=len(oldv-new),
                     fullup=int(new==g[i]!=oldv),fulldown=int(oldv==g[i]!=new))
            diff+=h/len(g[i])
        near(diff/N,x["delta"])
        assert r==Counter(x["pairs"]),name
    out=gzip.compress(pack(details),mtime=0)
    dest=P/"review.json.gz"
    with dest.open("xb") as f:
        f.write(out)
    dest.chmod(0o400)
    snap=dict(at=now(),n=N,labels=sum(map(len,g.values())),reasons=reasons,cells=len(summary),
              network=network,measurements=filehash(P/"evaluation.json"),reviewer=filehash(P/"review.py"),
              export=filehash(dest),size=len(out),note="Position indices 1-10, K T A B; qid 0-1542.")
    save("audit.json",snap)
    print(snap,flush=True)
if __name__=="__main__":
    crosscheck()
