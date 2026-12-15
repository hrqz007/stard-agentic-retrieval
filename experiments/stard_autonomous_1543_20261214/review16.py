"""Offline audit of both sealed pilot runs. Never issue a model request."""
from adapter16 import *
from threadsafe16 import SafeLibrary
from math import fsum
R=P/"repair"
F=B/"stard_failure_1543_20261214"
U=B/"stard_fusion_1543_20261214"
D=B/"stard_fulljudge_1543_20261214"

def receipts():
    base=read(P/"predictions.json")
    patch=read(R/"predictions.json")
    lock=read(R/"lock.json")["scope"]
    assert lock["previous"]==hashfile(P/"predictions.json")
    assert base["lock"]==hashfile(P/"pilot_lock.json") and patch["lock"]==hashfile(R/"lock.json")
    assert lock["sample"]==read(P/"pilot_lock.json")["scope"]["sample"]==sample()
    assert lock["oldbill"]==base["ledger"]
    assert all(hashfile(P/n)==h for n,h in lock["scope"].items())
    assert all(hashfile(P/n)==h for n,h in read(P/"pilot_lock.json")["scope"]["src"].items())
    log={}
    for root,source,bill,out in [(P,"base",base["ledger"],base["outcomes"]),(R,"repair",patch["extra"],patch["outputs"])]:
        assert set(out)==set(map(str,sample()))
        assert all(hashfile(root/f"trace_{i}.json")==h for i,h in out.items())
        j=root/"calls"
        files=sorted(j.glob("*.json"))
        assert {p.stem for p in files}=={p.stem for p in j.glob("*.sent")} and not list(j.glob("*.tmp"))
        assert digest(pack({p.name:hashfile(p) for p in files}))==bill["digest"]
        recs=list(map(read,files))
        assert len(recs)==bill["n"] and not bill["reserve"]
        assert abs(fsum(x["charge"] for x in recs)-bill["spent"])<1e-9
        for x in recs:
            assert x["i"] in sample() and x["status"]=="ok" and x["model"]==CFG["model"]
            k=(source,x["i"],x["slot"])
            assert k not in log
            log[k]=x
    assert len({(x["i"],x["payload"]) for x in log.values()})==len(log)
    assert abs(fsum(x["charge"] for x in log.values())-patch["combined"])<1e-9
    assert abs(patch["total"]-91.30-patch["combined"])<1e-9 and patch["combined"]<3 and patch["total"]<200
    return log,dict(initial=base["ledger"]["n"],added=patch["extra"]["n"],total=len(log),reuse=patch["usage"]["base"],
        thinking=sum(bool(x["reasoning_signal"]) for x in log.values()),initial_charge=base["ledger"]["spent"],
        added_charge=patch["extra"]["spent"],combined=patch["combined"],project=patch["total"])

def replay(root,i,q,db,log,seen):
    v=read(root/f"trace_{i}.json")
    assert v["qid"]==i and v["question"]==digest(q.encode())
    s=Session(q,db)
    errors=[]
    for turn,a in enumerate(v["calls"],1):
        key=(a.get("source","base"),i,a["slot"])
        seen.add(key)
        r=log[key]
        b=s.request()
        assert a["payload"]==digest(b)==r["payload"] and a["thinking"]==r["reasoning_signal"]
        body=json.loads(b)
        assert body["thinking"]=={"type":"enabled"} and body["reasoning_effort"]=="high"
        data=json.loads(body["messages"][1]["content"])
        assert data["question"]==q
        if turn==1:
            assert data=={"question":q}
        else:
            assert set(data)<={"question","history","documents","remaining","validation_error"}
            for ref,title,txt in data["documents"]:
                full=db.articles[s.ids[ref]]
                assert title==full[0] and txt==(full[1] if ref in s.open else None)
        try:
            if root==R:
                obj,fix=normalize_action(r["raw"])
                assert fix==a["fix"]
            else:
                obj=parse(r["raw"])
            s.act(obj)
        except Invalid as err:
            errors.append(dict(turn=turn,error=str(err)))
            if len(errors)>1 or turn==LIMIT+2:
                s.fallback("invalid")
                break
            s.error=str(err)
    assert errors==v["errors"] and all(v[k]==y for k,y in s.snapshot().items())
    return v

def compare_inputs():
    assert hashfile(F/"BASELINE.sha256")=="e4c88d61b65d2c539af966be9f43265805bcc31765247bf3ff85dd6fd931d6fe"
    assert hashfile(F/"cases.jsonl")=={n:h for h,n in (s.split() for s in (F/"BASELINE.sha256").read_text().splitlines())}["cases.jsonl"]
    g={r["qid"]:set(r["doc_ids"]) for r in rows(F/"cases.jsonl") if r["qid"] in sample()}
    assert len(g)==5 and all(g.values())
    others={}
    assert hashfile(D/"FINAL.sha256")=="3e885d81a1665344fd526b52a840e669e1fef0260b1e7cb9ce92d461375241fd"
    assert hashfile(U/"FINAL.sha256")==read(D/"input_lock.json")["scope"]["upstream"]
    for name,d,f,m in [("E12P",U,"protected.jsonl","protect_done.json"),("E15",D,"sealed.jsonl","done.json")]:
        assert hashfile(d/f)==read(d/m)["pred"]
        others[name]={r["i"]:r["ids"] for r in rows(d/f) if r["i"] in g}
        assert len(others[name])==5 and all(len(set(z))==len(z)==10 for z in others[name].values())
    return g,others

def positions(ranked,g):
    return [n for n,d in enumerate(ranked,1) if d in g]

def describe(v,g):
    ids=v["mapping"]
    opened={ids[a-101] for a in v["opened"]}
    result=v["ranking"]
    steps=[]
    hold=set()
    for t in v["history"]:
        found={ids[a-101] for a in t["refs"]}
        steps.append([t["tool"],t.get("depth",len(t["refs"])),len((found-hold)&g)])
        hold.update(found)
    assert hold==set(ids)
    return dict(route=steps,status=v["status"],turns=len(v["calls"]),errors=len(v["errors"]),
        normalized=sum(bool(a.get("fix")) for a in v["calls"]),docs=len(ids),texts=len(opened),
        retrieved=len(g&hold),read=len(g&opened),missed=len(g-hold),unread=len((g&hold)-opened),
        ranked=len(result),title_only=[n for n,a in enumerate(result,1) if a not in opened],hits=positions(result,g))

def aggregate(a):
    z={}
    for k in (1,5,10):
        ix=[sum(r<=k for r in v) for v,g in a]
        z[str(k)]=dict(questions=sum(x>0 for x in ix),all_found=sum(x==g for x,(_,g) in zip(ix,a)),
                   matched=sum(ix),macro_recall=fsum(x/g for x,(_,g) in zip(ix,a))/len(a))
    return z

def main():
    log,bill=receipts()
    qs=inputs()
    db=SafeLibrary()
    used=set()
    a={i:replay(P,i,qs[i],db,log,used) for i in sample()}
    b={i:replay(R,i,qs[i],db,log,used) for i in sample()}
    assert set(log)==used
    g,other=compare_inputs()
    out=[]
    for i in sample():
        before=describe(a[i],g[i])
        final=describe(b[i],g[i])
        x={n:positions(r[i],g[i]) for n,r in other.items()}
        x.update(first=before["hits"],fixed=final["hits"])
        out.append(dict(qid=i,gold=len(g[i]),first=before,fixed=final,rank=x,
            added_vs_12p=len((set(b[i]["ranking"])-set(other["E12P"][i]))&g[i]),
            lost_vs_12p=len((set(other["E12P"][i])-set(b[i]["ranking"]))&g[i]),
            different_vs_15=len(set(b[i]["ranking"])-set(other["E15"][i]))))
    table={name:aggregate([(x["rank"][name],x["gold"]) for x in out]) for name in out[0]["rank"]}
    sources={str(k.relative_to(B)):hashfile(k) for k in [P/"predictions.json",R/"predictions.json",
        P/"review16.py",F/"cases.jsonl",U/"protected.jsonl",D/"sealed.jsonl"]}
    report=dict(sources=sources,sample=sample(),labels=sum(map(len,g.values())),billing=bill,per_case=out,totals=table)
    if not (P/"summary.json").exists():
        save(P/"summary.json",report)
    assert read(P/"summary.json")==report
    print(now(),"Verified",hashfile(P/"summary.json"),bill)
    for r in out:
        print(r["qid"],r["gold"],r["rank"],r["fixed"]["retrieved"],r["fixed"]["read"],r["fixed"]["title_only"])
if __name__=="__main__":
    main()
