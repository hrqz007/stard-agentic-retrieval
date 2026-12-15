"""Post-seal, offline evaluation. Reconstruct all request inputs; never contact the model."""
from agent import *
from library16 import rows
from collections import Counter
from math import fsum
F=B/"stard_failure_1543_20261214"
U=B/"stard_fusion_1543_20261214"
D=B/"stard_fulljudge_1543_20261214"

def frozen():
    a=read(ROOT/"sealed.json")
    assert a["lock"]==sha(ROOT/"lock.json")=="a9b7adbe8be1b60e5aa65ee7405be6f05f20b7e76c5a0619f6eae20ee07783ff"
    cfg=read(ROOT/"lock.json")["config"]
    assert all(sha(ROOT/n)==v for n,v in cfg["src"].items()) and cfg["ids"]==IDS
    assert set(a["outcomes"])==set(map(str,IDS))
    assert all(sha(ROOT/f"trace_{k}.json")==v for k,v in a["outcomes"].items())
    files=sorted((ROOT/"calls").glob("*.json"))
    assert {p.stem for p in files}=={p.stem for p in (ROOT/"calls").glob("*.sent")}
    b=a["bill"]
    assert digest(pack({p.name:sha(p) for p in files}))==b["digest"] and len(files)==b["count"]
    records=[read(p) for p in files]
    assert all(x["i"] in IDS and x["charge"]>=0 for x in records)
    assert abs(fsum(x["charge"] for x in records)+cfg["carry"]-b["total"])<1e-8
    assert b["total"]<200 and b["spent"]+b["reserve"]<cfg["max_fee"]
    return b

def verify(i,v,q,db):
    assert v["question"]==digest(q.encode()) and v["qid"]==i
    s=Reviewed(q,db)
    accepted=[]
    bad=[]
    for turn,c in enumerate(v["calls"],1):
        payload=s.request()
        ev=read(ROOT/"calls"/(c["slot"]+"_"+str(i)+".json"))
        assert c["phase"]==s.phase() and ev["i"]==i and ev["slot"]==c["slot"]
        assert ev["payload"]==c["payload"]==digest(payload)
        assert ev["model"]=="deepseek-flash" and ev["status"] in ("ok","ended_length")
        body=json.loads(payload)
        assert body["thinking"]=={"type":"enabled"} and body["reasoning_effort"]=="high"
        data=json.loads(body["messages"][1]["content"])
        assert data["question"]==q
        if turn==1:
            assert data=={"question":q}
        docs={}
        for ref,title,txt in data.get("documents",[]):
            name,full=db.articles[s.ids[ref]]
            assert title==name and txt==(full if ref in s.open else None)
            if txt is not None:
                docs[ref]=txt
        audit=s.phase()=="audit"
        if audit:
            assert set(docs)==s.open and set(data["proposal"])<=set(docs)
            assert data["remaining"]==5-len(s.history) and data["distinct_queries"]==len(s.orders)
        if ev["status"]!="ok":
            s.abstain(ev["status"])
            break
        try:
            obj,fix=normalize_action(ev["raw"])
            assert fix==c["normalized"]
            s.act(obj)
            if audit:
                ck=s.checks[-1]
                assert all(x["quote"] in docs[x["ref"]] for x in ck["checks"])
                assert all(docs[r] and docs[r]==db.articles[s.ids[r]][1] for r in ck["refs"])
                assert ck["decision"]!="continue" or (ck["gap"] and data["remaining"]>0)
                accepted.append(ck)
        except Invalid as e:
            bad.append(dict(turn=turn,phase=s.phase(),error=str(e)))
            if len(bad)>2:
                s.abstain("invalid")
            else:
                s.error=str(e)
    if s.result is None:
        s.abstain("cap")
    assert bad==v["errors"] and all(v[k]==r for k,r in s.snapshot().items())
    if v["ranking"]:
        assert accepted[-1]["decision"]=="submit" and len(s.result)==min(len(s.ids),10)
        assert [s.ids[r] for r in accepted[-1]["refs"]]==v["ranking"]
    assert all(a["step"]<b["step"] for a,b in zip(accepted,accepted[1:]))
    assert len(v["history"])<=LIMIT

def references():
    assert hashfile(F/"BASELINE.sha256")=="e4c88d61b65d2c539af966be9f43265805bcc31765247bf3ff85dd6fd931d6fe"
    assert hashfile(F/"cases.jsonl")=={n:h for h,n in (s.split() for s in (F/"BASELINE.sha256").read_text().splitlines())}["cases.jsonl"]
    gold={r["qid"]:set(r["doc_ids"]) for r in rows(F/"cases.jsonl") if r["qid"] in IDS}
    assert set(gold)==set(IDS) and all(gold.values())
    assert hashfile(D/"FINAL.sha256")=="3e885d81a1665344fd526b52a840e669e1fef0260b1e7cb9ce92d461375241fd"
    assert hashfile(U/"FINAL.sha256")==read(D/"input_lock.json")["scope"]["upstream"]
    prev={}
    for name,d,f,m in [("E12P",U,"protected.jsonl","protect_done.json"),("E15",D,"sealed.jsonl","done.json")]:
        assert hashfile(d/f)==read(d/m)["pred"]
        prev[name]={r["i"]:r["ids"] for r in rows(d/f) if r["i"] in IDS}
        assert set(prev[name])==set(IDS) and all(len(set(z))==len(z)==10 for z in prev[name].values())
    return gold,prev

def detail(v,g,prev,db):
    i=v["qid"]
    def ids(refs):
        return [v["mapping"][r-101] for r in refs]
    def hit(docs):
        return [k for k,d in enumerate(docs,1) if d in g]
    old={n:hit(y[i]) for n,y in prev.items()}
    found=set(v["mapping"])&g
    viewed=set(ids(v["opened"]))&g
    result=v["ranking"]
    chosen=set(result)&g
    assert chosen<=viewed<=found
    checks=v["reviews"]
    proposals=checks+([v["pending"]] if v["pending"] else [])
    first=ids(proposals[0]["proposal"]) if proposals else []
    last=ids(proposals[-1]["proposal"]) if proposals else []
    data=dict(qid=i,labels=len(g),pos={**old,"proposal":hit(first),"E16R":hit(result)},status=v["status"],
        docs=len(v["mapping"]),full=len(v["opened"]),n=len(result),retrieved=len(found),read=len(viewed),
        omitted=len(found-chosen) if result else 0,failed=len(found-chosen) if not result else 0,
        route=[a["tool"]+":"+str(a.get("depth",len(a["refs"]))) for a in v["history"]],
        proposed=len(proposals),audits=len(checks),reopen=sum(a["decision"]=="continue" for a in checks),
        expanded=sum(len(a["auto"]) for a in proposals),quotes=sum(len(a["checks"]) for a in checks),
        revised=bool(result and result!=last),new=len(set(result)-set(last)),
        retries=len(v["errors"]),wire=sum(bool(c["normalized"]) for c in v["calls"]),
        calls=len(v["calls"]),limited=len(v["history"])==LIMIT,phase=v["calls"][-1]["phase"])
    proof=dict(qid=i,focus=[a["focus"] for a in v["history"]],opened=v["opened"],final=result,proposal=first,
        labels=[dict(doc=k,title=db.articles[k][0],available=k in found,full=k in viewed,selected=k in chosen) for k in sorted(g)],
        checks=[dict(step=a["step"],decision=a["decision"],gap=a["gap"],distinct=a["distinct"],
            issues=[dict(issue=x["issue"],doc=ids([x["ref"]])[0]) for x in a["checks"]]) for a in checks])
    return data,proof

def metrics(cases,key):
    def at(k):
        a=[sum(r<=k for r in x["pos"][key]) for x in cases]
        y=[x["labels"] for x in cases]
        return dict(matched=sum(a),macro=fsum(s/n for s,n in zip(a,y))/len(y),
            complete=sum(s==n for s,n in zip(a,y)),hit=sum(s>0 for s in a))
    return {str(n):at(n) for n in (1,5,10)}

def export(n,d):
    p=ROOT/n
    if not p.exists():
        save(p,d)
    assert read(p)==d
    return sha(p)

def main():
    bill=frozen()
    db=SafeLibrary()
    qs=inputs()
    outcomes={i:read(ROOT/f"trace_{i}.json") for i in IDS}
    for i in IDS:
        verify(i,outcomes[i],qs[i],db)
    gold,prev=references()
    pairs=[detail(outcomes[i],gold[i],prev,db) for i in IDS]
    cases=[k for k,_ in pairs]
    checks=[e for _,e in pairs]
    extra=export("evidence.json",checks)
    totals={k:sum(x[k] for x in cases) for k in ("labels","n","retrieved","read","omitted","failed",
        "proposed","audits","reopen","expanded","quotes","revised","new","retries","wire","calls","limited")}
    assert totals["retrieved"]==totals["omitted"]+totals["failed"]+sum(len(x["pos"]["E16R"]) for x in cases)
    assert totals["calls"]==sum(bill["states"].get(n,0) for n in ("ok","ended_length"))
    table={k:metrics(cases,k) for k in ("E12P","E15","proposal","E16R")}
    pins={str(k.relative_to(B)):hashfile(k) for k in (ROOT/"sealed.json",ROOT/"evaluate.py",F/"cases.jsonl",U/"protected.jsonl",D/"sealed.jsonl")}
    doc=dict(inputs=pins,bill=bill,trace=extra,totals=totals,metrics=table,states=Counter(x["status"] for x in cases),cases=cases)
    print(now(),export("summary.json",doc),bill,totals,doc["states"])
    for x in cases:
        print(x["qid"],x["status"],x["pos"],x["retrieved"],x["labels"],x["quotes"])
if __name__=="__main__":
    main()
