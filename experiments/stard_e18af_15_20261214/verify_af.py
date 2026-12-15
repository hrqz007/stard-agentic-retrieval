"""Offline ledger and action verification. Must succeed before relevance lookup."""
from agent_af import *
from collections import Counter
from math import fsum

LOCK="867d7c58bc465029859d767ce866269f6dc9f32af7605887f8f613cf0eec6f7d"
def frozen():
    seal=read(ROOT/"sealed.json")
    assert seal["lock"]==sha(ROOT/"lock.json")==LOCK
    cfg=read(ROOT/"lock.json")["config"]
    assert all(sha(ROOT/k)==v for k,v in cfg["src"].items())
    assert cfg["ids"]==IDS and list(ARMS)==cfg["arms"] and cfg["previous"]==LAST["sealed.json"]
    assert set(seal["outcomes"])=={f"{a}_{i}.json" for a in ARMS for i in IDS}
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

def replay(calls,used,rec,arm,q,db):
    steps=iter(rec["log"])
    def ask(stage,data,validate):
        assert data["question"]==q
        rank=stage in ("rank","free_rank")
        if stage=="action1":
            assert arm=="F" and data=={"question":q}
        elif stage.startswith("action"):
            assert arm=="F" and set(data)=={"question","history","documents","remaining"}
        elif stage=="free_rank":
            assert arm=="F" and set(data)=={"question","history","documents","count"}
        elif stage=="rank":
            assert arm=="A" and set(data)=={"question","issues","documents","count","evidence","initial"}
        else:
            assert set(data)=={"question","issues","documents","searches"}
        if rank:
            assert len(data["documents"])==len(rec["mapping"])
        for j,(ref,title,t) in enumerate(data.get("documents",[])):
            text=t if rank else "".join(v for _,v in t)
            assert ref==f"D{j+1:03d}" and (title,text)==db.articles[rec["mapping"][j]]
            if not rank:
                assert all(s==ref+f":S{k:03d}" for k,(s,_) in enumerate(t,1))
        if stage=="rank":
            assert data["initial"]==[f"D{k:03d}" for k in range(1,11)]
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
    for i,case in cases.items():
        q,plan=case
        assert cfg["inputs"][str(i)]==digest(pack(case))
        for arm in ARMS:
            y=read(ROOT/f"{arm}_{i}.json")
            assert y["i"]==i and y["arm"]==arm
            ask,steps=replay(calls,used,y,arm,q,db)
            if arm=="A":
                assert y["plan"]==e.LAST[f"P_{i}.json"]
                path=e.PREV/f"A_{i}.json"
                assert sha(path)==e.LAST[path.name]
                old=read(path)
                pool=Planned(db,q,plan)
                assert pool.ids==old["mapping"][:old["initial"]] and pool.fused==old["initial_rrf"]
                result=pool.result(ask)
                audits=[y["checks"]]+([y["rechecked"]] if y["extra"] else [])
            else:
                assert y["plan"] is None and y["log"][0]["stage"]=="action1"
                result=Free(db,q).run(ask)
                assert len(y["audits"])<=2 and y["search_count"]<=5
                audits=y["audits"]
            assert next(steps,None) is None and all(y[k]==v for k,v in result.items())
            assert len(y["mapping"])==len(set(y["mapping"]))<=200
            if y["status"]=="ok":
                assert len(y["ranking"])==len(set(y["ranking"]))==min(10,len(y["mapping"]))
                assert set(y["ranking"])<=set(y["mapping"])
            else:
                assert not y["ranking"]
            for group in audits:
                for state,key,quote,_ in group or []:
                    if key:
                        d,s=key.split(":")
                        article=db.articles[y["mapping"][int(d[1:])-1]][1]
                        assert dict(segments(d,article))[key]==quote and quote in article
                    else:
                        assert not quote and state in ("external","missing")
            logs[arm,i]=y
    assert used=={k for k,u in calls.items() if u["status"] in ("ok","ended_length")}
    print("Verified all 15 paired inputs, actions, original pools, full text and final rankings",b)
    return db,logs,b
if __name__=="__main__":
    verify()
