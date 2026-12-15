"""Shanghai E15: one blinded choice from full statute texts. No label imports."""
from pathlib import Path
import sys,json,hashlib,os,math,time,fcntl
from collections import Counter
P=Path(__file__).resolve().parent
B=P.parent
U=B/"stard_fusion_1543_20261214"
V=B/"stard_gap_1543_20261214"
sys.path.insert(0,str(U))
sys.path.insert(0,str(V))
import foundation as f
import fuse
from foundation import now,filehash as sha,pack,receipt as read,records,N
assert __debug__ and N==1543 and f.old.MODEL=="deepseek-flash"
cfg=read(P/"prompt.json")
assert cfg["model"]==f.old.MODEL and cfg["thinking"]=={"type":"enabled"}
assert cfg["reasoning_effort"]=="high" and "temperature" not in cfg and cfg["max_tokens"]==6144
CARRY=74.56
def save(n,x,lines=False):
    p=P/n
    with p.open("xb") as w:
        w.writelines(map(pack,x if lines else [x]))
        w.flush()
        os.fsync(w.fileno())
    p.chmod(0o400)
    return sha(p)
def rows(p):
    return list(records(p))
def pinned():
    h=fuse.manifest(U,"53266e11f7040abe75addcd7b665b4181a969a9e0c69fc7734bf8d65648863ba")
    for n in ("fuse.py","lists.jsonl","list_lock.json","cost.json","actions.jsonl","protected.jsonl","judge_lock.json"):
        assert h[n]==sha(U/n)
    assert sha(V/"foundation.py")==fuse.manifest(V,fuse.UPSTREAM)["foundation.py"]
    f.pins()
    prev=read(U/"cost.json")
    assert math.ceil(100*(prev["carry"]+max(prev["observed_delta"],prev["estimate"])))/100==CARRY
    assert sha(B/"data/corpus.jsonl")=="15c77a1333d947ec88cf4cb4c99d70dafd946ec91d35f2bbc77824817c7f7fa4"
    assert sha(U/"lists.jsonl")==read(U/"list_lock.json")["pred"]
    return {n:sha(P/n) for n in ("run.py","api15.py","prompt.json","protocol.md")}
def build():
    code=pinned()
    vs=f.initial()
    db={r["id"]:[r["name"],r["content"]] for r in records(B/"data/corpus.jsonl")}
    assert len(db)==55348
    jobs=[]
    mapping=[]
    cnt=Counter()
    for i,(v,z) in enumerate(zip(vs,records(U/"lists.jsonl"),strict=True)):
        assert i==v["i"]==z["i"]
        a=z["ids"]
        t,d=a["T"],a["D"]
        assert len(t)==10 and t==v["base"]["T"]["ids"] and d==v["base"]["D"]["ids"]
        cand=[t[9]]+[j for j in d if j not in t]
        assert cand[1:]==a["novel"]
        opts=sorted(cand,key=lambda j:f.sha(f"full15:20261214:{i}:{j}".encode()))
        assert len(opts)==len(set(opts)) and not set(t[:9]).intersection(opts)
        m=dict(i=i,order=opts,original=opts.index(t[9])+1)
        if len(opts)>1:
            full=t[:9]+opts
            assert all(isinstance(db[k][1],str) and db[k][1].strip() for k in full)
            lengths=[len(db[k][1]) for k in full]
            cnt.update(articles=len(full),characters=sum(lengths),long=sum(n>144 for n in lengths),questions=1)
            cnt["max_body"]=max(max(lengths),cnt["max_body"])
            cnt["max_body_sum"]=max(sum(lengths),cnt["max_body_sum"])
            obj=dict(question=v["q"],fixed=[db[k] for k in t[:9]],
                options=[dict(choice=j,title=db[k][0],text=db[k][1]) for j,k in enumerate(opts,1)])
            prompt=json.dumps(obj,ensure_ascii=False,separators=(",",":"))
            body=pack(dict(**{k:x for k,x in cfg.items() if k!="system"},
                messages=[dict(role="system",content=cfg["system"]),dict(role="user",content=prompt)]))
            assert len(body)<800000 and json.loads(json.loads(body)["messages"][-1]["content"])==obj
            m.update(payload=f.sha(body))
            jobs.append((i,body))
        mapping.append(m)
    assert (len(mapping),len(jobs),cnt["articles"],cnt["characters"],cnt["long"])==(1543,1521,21109,2694288,6477)
    spec=dict(code=code,upstream=sha(U/"FINAL.sha256"),corpus=sha(B/"data/corpus.jsonl"),counts=cnt,
        inputs=f.sha(pack(mapping)),carry=CARRY,n=len(mapping),model=cfg["model"],stop=199.0)
    return vs,db,mapping,jobs,spec
def choose(reply,q,opts,db):
    def obj(pairs):
        if len(dict(pairs))!=len(pairs):
            raise ValueError
        return dict(pairs)
    if reply["status"]!="ok":
        return 0,"length",{}
    try:
        z=json.loads(reply["raw"],object_pairs_hook=obj)
    except (ValueError,TypeError):
        return 0,"json",{}
    if not isinstance(z,dict) or set(z)!={"choice","anchor","quote"}:
        return 0,"schema",{}
    j,a,b=z["choice"],z["anchor"],z["quote"]
    if type(j)!=int or not 1<=j<=len(opts):
        return 0,"choice",{}
    if not isinstance(a,str) or len("".join(a.split()))<2 or a not in q:
        return 0,"anchor",{}
    if not isinstance(b,str) or len("".join(b.split()))<6 or b not in db[opts[j-1]][1]:
        return 0,"quote",{}
    return j,"valid",dict(anchor=a,quote=b)
def run(op,threads):
    import api15
    guard=(P/"guard").open("a")
    fcntl.flock(guard,f.fcntl.LOCK_EX|f.fcntl.LOCK_NB)
    vs,db,mp,jobs,spec=build()
    api15.configure()
    if op=="pin":
        assert f.bill()["count"]==0
        before=f.checkcash()
        upper=min(spec["stop"],before+CARRY-1.)
        worst=sum(api15.reserve(b) for i,b in jobs)
        assert upper>CARRY+1
        save("choices.jsonl",mp,True)
        save("input_lock.json",dict(at=now(),scope=spec,mapping=sha(P/"choices.jsonl"),before=before,upper=upper,
                                  reserved_first=worst))
        for n in spec["code"]:
            (P/n).chmod(0o400)
        print("E15 pinned",now(),dict(spec["counts"]),"upper",upper,"reserve for all",round(worst,3),flush=True)
        return
    z=read(P/"input_lock.json")
    assert z["scope"]==spec and z["mapping"]==sha(P/"choices.jsonl") and mp==rows(P/"choices.jsonl")
    assert z["upper"]<=199 and z["upper"]<=CARRY+z["before"]-1
    if op=="collect":
        assert not (P/"done.json").exists()
        f.runjobs("J",jobs,threads)
        return
    assert op in ("finish","verify")
    f.runjobs("J",jobs,1,False)
    answers={i:f.resolved("J",i,b) for i,b in jobs}
    acts=[]
    qc=Counter()
    for i,m in enumerate(mp):
        v=vs[i]
        t,d=[v["base"][s] for s in "TD"]
        if i in answers:
            j,reason,cite=choose(answers[i],v["q"],m["order"],db)
            qc["thinking_confirmed"]+=answers[i]["reasoning_signal"]
            if j:
                reason="retain" if j==m["original"] else "swap"
                if reason=="swap":
                    k=m["order"][j-1]
                    assert k in d["ids"] and k not in t["ids"]
        else:
            assert len(m["order"])==1
            j,reason,cite=0,"no_choice",{}
        res=t["ids"][:9]+[m["order"][j-1]] if j else t["ids"]
        assert (res!=t["ids"])==(reason=="swap") and len(set(res))==10
        altered=any(x["strict"]!=x["ids"] for x in (t,d))
        qc[reason]+=1
        qc["valid"]+=bool(j)
        qc["strict_suppressed"]+=altered and reason=="swap"
        acts.append(dict(i=i,choice=j,why=reason,cite=cite,ids=res,strict=t["strict"] if altered else res))
    if op=="finish":
        seal=dict(at=now(),lock=sha(P/"input_lock.json"),counts=qc,pred=save("sealed.jsonl",acts,True),
                  calls=f.trail("J"),bill=f.bill())
        save("done.json",seal)
    a=read(P/"done.json")
    assert a["lock"]==sha(P/"input_lock.json") and a["calls"]==f.trail("J") and a["pred"]==sha(P/"sealed.jsonl")
    assert a["bill"]==f.bill() and a["counts"]==qc and acts==rows(P/"sealed.jsonl")
    print(now(),op,qc,a["bill"],flush=True)
if __name__=="__main__":
    sys.modules["run"]=sys.modules[__name__]
    run(sys.argv[1],int(sys.argv[2]) if len(sys.argv)>2 else 1)
