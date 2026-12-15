"""Single-slot adjudication over locked, answer-free E7/E6 results."""
from fuse import *
import re
sys.path.insert(0,str(V))
import foundation as f
assert f.P==V and f.old.MODEL=="deepseek-flash"
spec=read(P/"judge_spec.json")
assert spec["model"]==f.old.MODEL and spec["budget_new"]==10 and spec["budget_total"]==200
assert f.old.OPTIONS["thinking"]=={"type":"disabled"} and f.old.OPTIONS["temperature"]==0
def scope14():
    return {k:sha(P/k) for k in ("judge.py","judge_plan.md","judge_spec.json","run_lock.json","list_lock.json",
        "follow.py","H_effects.json","protect_done.json","audit.json","fuse.py")}
def budget():
    assert sha(V/"foundation.py")==manifest(V,UPSTREAM)["foundation.py"]
    f.pins()
    f.J=P/"calls"
    f.J.mkdir(exist_ok=True)
    f.CARRY=scope()["carry"]
    f.LIMIT=min(spec["budget_total"],f.CARRY+spec["budget_new"])-0.05
    f.cap=lambda:f.LIMIT
    assert f.CARRY<73 and f.LIMIT-f.CARRY<10
def clip(db,index):
    title,t=db[index]
    parts=[t[:108],t[-36:]] if len(t)>144 else [t]
    assert "[…节选…]".join(parts)==f.old.clip(t,spec["clip"])
    return dict(title=title,parts=parts,truncated=len(t)>144)
def form(q,x,db):
    ts=x["T"]
    assert len(ts)==10
    payload=dict(question=q,fixed=[clip(db,k) for k in ts[:9]],incumbent=clip(db,ts[9]),
        alternatives=[dict(choice=j,**clip(db,k)) for j,k in enumerate(x["novel"],1)])
    return f.pack(dict(**f.old.OPTIONS,max_tokens=spec["max_tokens"],messages=[
        dict(role="system",content=spec["system"]),
        dict(role="user",content=json.dumps(payload,ensure_ascii=False,separators=(",",":")))]))
def unique(seq):
    d=dict(seq)
    if len(d)!=len(seq):
        raise ValueError("duplicate")
    return d
def decide(u,q,opts,db):
    if u["status"]!="ok":
        return 0,"length",{}
    try:
        z=json.loads(u["raw"],object_pairs_hook=unique)
    except (ValueError,TypeError):
        return 0,"json",{}
    if not isinstance(z,dict) or set(z)!=set("action choice facet anchor quote".split()):
        return 0,"schema",{}
    j=z["choice"]
    if type(j)!=int or any(not isinstance(z[k],str) for k in ("action","facet","anchor","quote")):
        return 0,"type",{}
    if z["action"]=="KEEP":
        return (0,"keep",{}) if (j,z["facet"],z["anchor"],z["quote"])==(0,"none","","") else (0,"bad_keep",{})
    if z["action"]!="SWAP" or not 1<=j<=len(opts):
        return 0,"choice",{}
    if z["facet"] not in ("condition","exception","relation","definition","procedure","effect"):
        return 0,"facet",{}
    a,t=z["anchor"],z["quote"]
    if len("".join(a.split()))<2 or a not in q:
        return 0,"anchor",{}
    if len("".join(t.split()))<6 or not any(t in seg for seg in clip(db,opts[j-1])["parts"]):
        return 0,"quote",{}
    return j,"swap",dict(facet=z["facet"],anchor=a,quote=t)
def selftest():
    db={4:("题名","甲乙丙丁戊己"+"法"*155+"证据") }
    def trial(**kw):
        z=dict(action="SWAP",choice=1,facet="effect",anchor="甲乙",quote="甲乙丙丁戊己")
        z.update(kw)
        return decide(dict(status="ok",raw=json.dumps(z)),"甲乙",[4],db)[1]
    assert trial()=="swap" and trial(quote="丙丁戊己证据")=="quote"
    assert trial(anchor="丙丁")=="anchor" and trial(choice=2)=="choice" and trial(choice=True)=="type"
    assert trial(action="KEEP",choice=0,facet="none",anchor="",quote="")=="keep"

def preparation():
    src=process(False)
    budget()
    selftest()
    vs=f.initial()
    db=f.old.corpus()
    jobs=[]
    for i,(v,x) in enumerate(zip(vs,src,strict=True)):
        assert x["i"]==i==v["i"]
        if x["ids"]["novel"]:
            b=form(v["q"],x["ids"],db)
            assert f.protection(b)<0.15
            jobs.append((i,b))
    assert len(jobs)==1521
    plan=dict(scope=scope14(),inputs=f.sha(f.pack([[i,f.sha(b)] for i,b in jobs])),
        n=N,tasks=len(jobs),model=f.old.MODEL,carry=f.CARRY,upper=f.LIMIT)
    return plan,src,vs,db,jobs
def execute(op,threads=1):
    lock=(P/"judge.guard").open("a")
    f.fcntl.flock(lock,f.fcntl.LOCK_EX|f.fcntl.LOCK_NB)
    plan,src,vs,db,jobs=preparation()
    if op=="pin":
        assert f.bill()["count"]==0
        before=f.checkcash()
        assert before>11
        save("judge_lock.json",dict(at=now(),plan=plan,before=before))
        for k in plan["scope"]:
            (P/k).chmod(0o400)
        print("locked",now(),len(jobs),"sufficient balance",before>11,"carry",f.CARRY,flush=True)
        return
    assert read(P/"judge_lock.json")["plan"]==plan
    assert op in ("collect","finish","verify")
    if op=="collect":
        assert not (P/"judge_done.json").exists()
        f.runjobs("J",jobs,threads)
        return
    f.runjobs("J",jobs,1,False)
    answers={i:f.resolved("J",i,b) for i,b in jobs}
    counts=Counter()
    records=[]
    for i,x in enumerate(src):
        a=x["ids"]
        j,code,cite=0,"no_choice",{}
        if a["novel"]:
            j,code,cite=decide(answers[i],vs[i]["q"],a["novel"],db)
        rank=a["T"][:9]+[a["novel"][j-1]] if j else a["T"]
        changed=any(x["strict"][s]!=a[s] for s in "TD")
        strict=x["strict"]["T"] if changed else rank
        assert len(rank)==len(set(rank))==10 and rank[:9]==a["T"][:9]
        assert bool(j)==(rank!=a["T"])
        counts[code]+=1
        counts["strict_inputs_changed"]+=changed
        counts["strict_swap_suppressed"]+=changed and bool(j)
        records.append(dict(i=i,choice=j,reason=code,cite=cite,ids=rank,strict=strict))
    if op=="finish":
        before=read(P/"judge_lock.json")["before"]
        delta=round(before-f.checkcash(),2)
        doc=dict(at=now(),pred=save("actions.jsonl",records,True),lock=sha(P/"judge_lock.json"),
            calls=f.trail("J"),counts=counts,ledger=f.bill(),cash_delta=delta)
        save("judge_done.json",doc)
    data=read(P/"judge_done.json")
    assert data["pred"]==sha(P/"actions.jsonl") and data["calls"]==f.trail("J")
    assert data["ledger"]==f.bill() and data["lock"]==sha(P/"judge_lock.json") and data["counts"]==counts
    assert records==rows(P/"actions.jsonl")
    print(now(),op,counts,data["ledger"],flush=True)
if __name__=="__main__":
    execute(sys.argv[1],int(sys.argv[2]) if len(sys.argv)>2 else 1)
