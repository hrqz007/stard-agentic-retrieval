"""Offline ledger and action verification. Must succeed before relevance lookup."""
from paired import *
from collections import Counter
from math import fsum

LOCK="4835a8599f993822ca2306a6849237f3054455628f3a28f86365d63828ccf927"
def frozen():
    seal=read(ROOT/"sealed.json")
    assert seal["lock"]==sha(ROOT/"lock.json")==LOCK
    cfg=read(ROOT/"lock.json")["config"]
    assert all(sha(ROOT/k)==v for k,v in cfg["src"].items())
    assert cfg["ids"]==IDS and list(ARMS)==cfg["arms"] and cfg["previous"]==LAST["sealed.json"]
    assert set(seal["outcomes"])=={f"{a}_{i}.json" for a in ("P",*ARMS) for i in IDS}
    assert all(sha(ROOT/k)==v for k,v in seal["outcomes"].items())
    b=seal["bill"]
    d=ROOT/"calls"
    files=sorted(d.glob("*.json"))
    assert not list(d.glob("*.tmp")) and {p.stem for p in files}=={p.stem for p in d.glob("*.sent")}
    assert len(files)==b["count"] and digest(pack({p.name:sha(p) for p in files}))==b["digest"]
    calls={}
    for p in files:
        e=read(p)
        assert e["i"] in IDS and p.stem==e["slot"]+"_"+str(e["i"]) and e["charge"]>=0
        calls[e["slot"],e["i"]]=e
    assert len(calls)==len(files) and Counter(y["status"] for y in calls.values())==b["states"]
    assert abs(fsum(y["charge"] for y in calls.values())+cfg["carry"]-b["total"])<1e-8
    assert b["spent"]+b["reserve"]<cfg["max_fee"] and b["total"]<200
    return cfg,b,calls

def replay(calls,used,rec,arm,q):
    steps=iter(rec["log"])
    def ask(stage,data,validate):
        assert data["question"]==q
        if stage=="plan":
            assert set(data)=={"question"}
        else:
            assert set(data)==({"question","issues","documents","count","evidence"} if stage=="rank" else
                               {"question","issues","documents","searches"})
            assert all(x[0]==j and type(x[2])==str and x[2] for j,x in enumerate(data["documents"],101))
        error=""
        for k in (1,2):
            c=next(steps)
            assert c["stage"]==stage and c["slot"].split("-")[0]==f"{arm}_{stage}_{k}"
            key=(c["slot"],rec["i"])
            assert key not in used
            used.add(key)
            ev=calls[key]
            body=request(stage,data,error)
            cfg=json.loads(body)
            assert cfg["reasoning_effort"]=="high" and cfg["thinking"]=={"type":"enabled"}
            assert c["payload"]==ev["payload"]==digest(body)
            assert ev["model"]==cfg["model"]=="deepseek-flash"
            if ev["status"]=="ok":
                try:
                    obj,fix=normalize_action(ev["raw"])
                    assert fix==c["fix"]
                    out=validate(obj)
                except Invalid as err:
                    error=str(err)
                else:
                    assert not c["error"]
                    return out
            else:
                assert ev["status"]=="ended_length"
                error=ev["status"]
            assert error==c["error"]
        raise End(stage+":"+error)
    return ask,steps

def verify():
    cfg,b,calls=frozen()
    used=set()
    db=SafeLibrary()
    cases=sources(db)
    logs={}
    for i,(q,rewrite) in cases.items():
        assert cfg["inputs"][str(i)]==digest(pack((q,rewrite)))
        p=read(ROOT/f"P_{i}.json")
        assert p["i"]==i
        ask,steps=replay(calls,used,p,"P",q)
        try:
            plan=ask("plan",dict(question=q),lambda o:valid_plan(o,q))
        except End:
            plan=None
        assert plan==p["plan"] and next(steps,None) is None
        for arm in ARMS:
            y=read(ROOT/f"{arm}_{i}.json")
            assert y["i"]==i and y["arm"]==arm and y["plan"]==sha(ROOT/f"P_{i}.json")
            ask,steps=replay(calls,used,y,arm,q)
            if plan is not None:
                pool=Pool(db,q,plan,arm,rewrite)
                result=pool.result(ask)
                assert all(y[k]==v for k,v in result.items())
                assert len(y["mapping"])==len(set(y["mapping"]))==y["initial"]+sum(r["count"] for r in y["extra"])
                if y["status"]=="ok":
                    assert len(y["ranking"])==min(10,len(y["mapping"]))
                    assert set(y["ranking"])<=set(y["mapping"])
                    assert len(y["checks"])==len(y["rechecked"])==len(plan["issues"])
                    assert any(r[0] in ("weak","missing") for r in y["checks"])==bool(y["extra"])
                    for group in [y["checks"]]+([y["rechecked"]] if y["extra"] else []):
                        for state,r,quote,query in group:
                            if r:
                                assert quote in db.articles[y["mapping"][r-101]][1]
            else:
                assert y["status"]=="plan_invalid" and not y["ranking"]
            assert next(steps,None) is None
            logs[arm,i]=y
    assert used=={k for k,e in calls.items() if e["status"] in ("ok","ended_length")}
    print("offline replay:",len(logs),"arms;",len(used),"valid transports",b["states"])
    return db,logs,b
if __name__=="__main__":
    verify()
