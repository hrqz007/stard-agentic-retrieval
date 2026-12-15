"""Propagate successful network-only recovery through the original blinded pipeline."""
from recover import *

def snapshot():
    return {f:filehash(P/f) for f in ("recover.py","rebuild.py","network_amendment.md")}

def run(live):
    bootstrap()
    assert (P/"pred_lock.json").is_file() and read("pred_lock.json")["high"]
    lock=(P/"guard").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert abs(ledger()[0]-read("accounting.json")["ledger"])<1e-6
    if live:
        assert not (P/"network_done.json").exists()
    R.mkdir(exist_ok=True)
    total=billing()
    assert total+ledger()[0]<LIMIT
    tok=api.key() if live else None
    vs=fill(dataset())
    db=old.corpus()
    bad=badkeys()
    if live:
        first=redo(bad,vs,db,tok)
    else:
        first={(i,s):resolved(i,s,payload(vs[i],s,db)) for i,s in bad}
    idx=sorted({i for i,s in bad})
    change={i:copy.deepcopy(vs[i]) for i in idx}
    full=copy.copy(vs)
    for i,v in change.items():
        full[i]=v
    if (P/"reretrieval.json").is_file():
        updates=read("reretrieval.json")
        for i in updates["pools"]:
            v=full[int(i)]
            v.update(updates["pools"][i])
    else:
        assert live
        recs=rebuild_pool(full,first)
        updates=dict(steps=recs,pools={str(i):{k:full[i][k] for k in ("s","c","extra")} for i,s in bad if s in "RW"})
        save("reretrieval.json",updates)
    newjobs=[]
    table={}
    def process(stages):
        jobs=[]
        for i in idx:
            v=full[i]
            for s in stages:
                tag=reuse(v,s)
                if tag:
                    continue
                raw=payload(v,s,db)
                oldpath=source(s,i)
                if oldpath.exists():
                    prev=json.loads(oldpath.read_bytes())
                    if prev["payload"]==sha(raw):
                        x=first.get((i,s),prev)
                        assert x["i"]==i and not network(x)
                        table[i,s]=x
                        continue
                jobs.append((i,"new"+s,raw))
        if live:
            step(tok,jobs,3)
        for i,tag,b in jobs:
            newjobs.append([i,tag,sha(b)])
            table[i,tag[3:]]=resolved(i,tag,b)
    def decode_row(i,s):
        v=full[i]
        cand=v["extra"] if s=="T" else v["c"]["20" if s=="M" else "200" if s=="D" else "50"]
        f=v["s"]["F"]
        x=table[i,s]
        assert x["payload"]==sha(payload(v,s,db))
        out,status,reason=prior_decode.parse(x,cand,f)
        assert len(out)==len(set(out))<=10 and set(out)<=set(cand)
        return dict(ids=out,strict=out if status=="ok" else f,flag=status,why=reason)
    y=list(records(P/"predictions.jsonl"))
    orig=copy.deepcopy(y)
    process("MK")
    for i in idx:
        v=full[i]
        y[i]["p"]["K"]=decode_row(i,"K")
        v["first"]=y[i]["p"]["K"]["ids"]
    process("QE")
    for i in idx:
        v=full[i]
        for s in "QE":
            choice,state=response(table[i,s],s)
            v["act"][s]=choice
            v["act"][s+"_status"]=state
        y[i]["choices"]=v["act"]
    process("TDH")
    patched=[]
    for i in idx:
        v=full[i]
        for s in "TDH":
            reuse_as=reuse(v,s)
            y[i]["p"][s]=y[i]["p"][reuse_as] if reuse_as else decode_row(i,s)
        for s in "QE":
            y[i]["p"][s]=y[i]["p"][v["act"][s]]
        patched.append(dict(i=i,short=decode_row(i,"M"),first=v["first"],route=v["act"]))
    checks=Counter()
    diffs=Counter()
    for v,o,z in zip(full,orig,y,strict=True):
        assert v["i"]==o["i"]==z["i"]
        assert (z==o) or v["i"] in idx
        for s,p in z["p"].items():
            checks[s+"_"+p["flag"]]+=1
            diffs[s]+=p["ids"]!=o["p"][s]["ids"]
            if s in "QE":
                assert p==z["p"][z["choices"][s]]
        for s in "QE":
            checks[s+"_choice_"+z["choices"][s]]+=1
    receipts={f.name:filehash(f) for f in sorted(R.glob("*.json"))}
    net=Counter()
    paid=reserve=0.
    for k in receipts:
        x=json.loads((R/k).read_bytes())
        if network(x):
            reserve+=x["charge"]
        else:
            paid+=x["charge"]
        net[x["status"]]+=1
    assert net["ok"]==len(bad)+len(newjobs)
    fee=read("accounting.json")["ledger"]+billing()
    assert fee<LIMIT
    plan=dict(failed=[list(t) for t in sorted(bad)],by=Counter(s for i,s in bad),affected=idx,
              count=len(idx),restored=len(first),propagated=newjobs,patch=patched)
    if not live:
        assert y==list(records(P/"complete.jsonl")) and read("lineage.json")==plan
        assert read("network_done.json")["receipts"]==sha(pack(receipts))
        print("Replay OK",len(idx),len(bad),net)
        return
    save("lineage.json",plan)
    written=save_rows("complete.jsonl",y)
    spec=dict(targets=len(idx),restored=len(first),original=Counter(s for i,s in bad),new_calls=newjobs,
           charged=round(paid,7),reserve=round(reserve,7),ledger=round(fee,7),receipts=sha(pack(receipts)),
           states=net,predictions=written,when=now(),n=N,changes=diffs,validation=checks,unresolved=0,
           sources={f:filehash(P/f) for f in ("pred_lock.json","network_lock.json","reretrieval.json",
                     "lineage.json","assess.py","assess_final.py")})
    save("network_done.json",spec)
    print(now(),"network restored",len(first),len(idx),len(newjobs),spec["original"],net,round(fee,3),diffs,written)

if __name__=="__main__":
    if sys.argv[1]=="pin":
        bootstrap(False)
        save("network_lock.json",dict(t=now(),code=snapshot()))
        print("pinned",now(),filehash(P/"network_lock.json"))
    else:
        assert sys.argv[1] in ("repair","verify")
        run(sys.argv[1]=="repair")
