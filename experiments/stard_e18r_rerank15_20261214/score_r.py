"""Post-seal rank and membership contrasts for the E18-R branch."""
from ablate import *
from math import fsum
from collections import Counter
F=e.F

def verified():
    freeze=read(ROOT/"sealed.json")
    assert sha(ROOT/"lock.json")==freeze["lock"]=="d2bed73ea4272c5da46970fbb27816df574d0d98020a24d2adaf1bb887350159"
    lock=read(ROOT/"lock.json")["config"]
    assert lock["previous_manifest"]==PIN and lock["ids"]==IDS
    assert all(sha(ROOT/n)==h for n,h in lock["src"].items())
    assert set(freeze["outcomes"])=={f"R_{i}.json" for i in IDS}
    assert all(sha(ROOT/n)==h for n,h in freeze["outcomes"].items())
    d=ROOT/"calls"
    receipts=sorted(d.glob("*.json"))
    assert {f.stem for f in receipts}=={f.stem for f in d.glob("*.sent")} and not list(d.glob("*.tmp"))
    bill=freeze["bill"]
    assert digest(pack({p.name:sha(p) for p in receipts}))==bill["digest"]
    inv=list(map(read,receipts))
    assert Counter(x["status"] for x in inv)==bill["states"]
    assert len(inv)==bill["count"] and all(x["i"] in IDS and x["slot"].startswith("R_rank_") for x in inv)
    assert abs(fsum(x["charge"] for x in inv)+lock["carry"]-bill["total"])<1e-9
    assert bill["total"]<200 and bill["spent"]+bill["reserve"]<lock["max_fee"]
    inputs=sources()
    traces={}
    oldseal=read(PREV/"sealed.json")["outcomes"]
    for i in IDS:
        original=inputs[i]
        assert digest(pack(original))==lock["inputs"][str(i)]
        a=read(ROOT/f"R_{i}.json")
        old=PREV/f"P_{i}.json"
        assert oldseal[old.name]==sha(old)==LAST[old.name]
        p=read(old)
        x=deepcopy(original["data"])
        seed=original["seed"]
        assert a["i"]==p["i"]==i and seed==a["seed"]==p["initial_rrf"]==p["mapping"][:10]
        assert p["status"]=="ok" and x["evidence"]==[z[:3] for z in p["checks"]]
        assert len(x["documents"])==len(seed)==len(set(seed))==10
        assert len(a["log"]) in (1,2)
        first=digest(request("rank",x))
        assert a["log"][0]["payload"]==first
        pfirst=next(z["payload"] for z in p["log"] if z["stage"]=="rank")
        assert (first==pfirst)==(not p["extra"])
        choose=Selection(x)
        error=""
        out=[]
        for j,t in enumerate(a["log"],1):
            assert t["stage"]=="rank" and not out
            rec=read(d/(t["slot"]+"_"+str(i)+".json"))
            assert t["payload"]==rec["payload"]==digest(request("rank",x,error))
            assert rec["model"]=="deepseek-flash" and rec["i"]==i and rec["slot"].startswith(f"R_rank_{j}-")
            if rec["status"]=="ok":
                try:
                    o,fix=normalize_action(rec["raw"])
                    assert t["fix"]==fix
                    out=choose(o)
                    error=""
                except Invalid as ex:
                    error=str(ex)
            else:
                assert rec["status"]=="ended_length"
                error=rec["status"]
            assert error==t["error"]
        assert a["ranking"]==[seed[int(z[1:])-1] for z in out]
        if out:
            assert len(out)==10 and set(a["ranking"])==set(seed) and a["status"]=="ok"
        else:
            assert a["status"]!="ok"
        traces[i]=(a,p)
    return traces,bill

def positions(ids,ref):
    return [j for j,d in enumerate(ids,1) if d in ref]
def delta(a,b,ref,k):
    x,y=set(a[:k])&ref,set(b[:k])&ref
    return [sorted(y-x),sorted(x-y)]
def metrics(data,method):
    m={}
    for k in (1,3,5,10):
        n=[sum(j<=k for j in x["pos"][method]) for x in data]
        m[str(k)]=dict(matched=sum(n),hits=sum(c>0 for c in n),
            complete=sum(c==x["num"] for c,x in zip(n,data)),
            macro=fsum(c/x["num"] for c,x in zip(n,data))/len(data))
    m["mrr10"]=fsum(1/x["pos"][method][0] if x["pos"][method] else 0 for x in data)/len(data)
    return m
def compare(data,a,b,k):
    out=dict(gain=[],loss=[],tie=[])
    for v in data:
        l,r=[sum(j<=k for j in v["pos"][t]) for t in (a,b)]
        out["gain" if l>r else "loss" if l<r else "tie"].append(v["qid"])
    return out
def export(name,d):
    p=ROOT/name
    if not p.exists():
        save(p,d)
    assert read(p)==d
    return sha(p)

def main():
    traces,bill=verified()
    assert sha(F/"cases.jsonl")==e.RANK["cases.jsonl"]
    g={x["qid"]:set(x["doc_ids"]) for x in rows(F/"cases.jsonl") if x["qid"] in IDS}
    assert len(g)==15 and sum(map(len,g.values()))==28
    report=[]
    order=[]
    for i,(a,p) in traces.items():
        base,r,z=a["seed"],a["ranking"],p["ranking"]
        groups=dict(E12P=base,R=r,P=z)
        order.append(dict(qid=i,**groups,labels=sorted(g[i])))
        pos={t:positions(v,g[i]) for t,v in groups.items()}
        new=[d for d in z[:5] if d not in base and d in g[i]]
        assert set(new)<=set(p["mapping"][10:])
        record=dict(qid=i,num=len(g[i]),pos=pos,extra=len(p["extra"]),same_input=not p["extra"],
            equal_rank=z==r,equal_top5_set=set(r[:5])==set(z[:5]),
            moved=sum(u!=v for u,v in zip(r,z)),r_vs_base5=delta(base,r,g[i],5),
            p_vs_r5=delta(r,z,g[i],5),p_vs_r10=delta(r,z,g[i],10),new_top5=new)
        report.append(record)
        print(i,record["extra"],pos)
    keys=["E12P","R","P"]
    pairs={f"{u}-{v}@{k}":compare(report,u,v,k) for u,v in [("R","E12P"),("P","R"),("P","E12P")] for k in (5,10)}
    ids={"no_extra":[r["qid"] for r in report if r["same_input"]],
         "extra":[r["qid"] for r in report if not r["same_input"]]}
    doc=dict(sealed=sha(ROOT/"sealed.json"),billing=bill,scorer=sha(ROOT/"score_r.py"),
        reference=sha(F/"cases.jsonl"),prior=sha(PREV/"sealed.json"),orders=export("orders.json",order),
        cases=export("cases.json",report),metrics={k:metrics(report,k) for k in keys},
        paired=pairs,subsets=ids)
    print(now(),export("summary.json",doc))
    print(doc["metrics"],pairs["P-R@5"])
if __name__=="__main__":
    main()
