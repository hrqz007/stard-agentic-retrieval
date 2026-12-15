"""Seal complete predictions before any validation-time label join."""
from collect import *

def parse(x,ds,base):
    if x["status"]!="ok":
        return base,"fallback",x["status"]
    try:
        ids=json.loads(x["raw"])["top"]
    except (KeyError,TypeError,ValueError):
        return base,"fallback","parse"
    if not isinstance(ids,list) or any(type(n)!=int for n in ids):
        return base,"fallback","type"
    size=min(10,len(ds))
    if len(ids)!=size:
        return base,"fallback","length"
    ok=list(dict.fromkeys(ds[n-101] for n in ids if 101<=n<101+len(ds)))
    if len(ok)==size:
        return ok,"ok","valid"
    why="range" if any(not 101<=n<101+len(ds) for n in ids) else "duplicate"
    return list(dict.fromkeys(ok+base+ds))[:size],"repair",why

def test():
    ds=list(range(9))
    f=ds[::-1]
    def t(v):
        return parse(dict(status="ok",raw=json.dumps({"top":v})),ds,f)
    assert t(list(range(101,110)))==(ds,"ok","valid")
    assert t([101]*9)==([0,*range(8,0,-1)],"repair","duplicate")
    assert t([200]*9)==(f,"repair","range")
    assert t([True]*9)==(f,"fallback","type")
    assert t([101])==(f,"fallback","length")
    assert parse(dict(status="ended_length"),ds,f)[1]=="fallback"
    assert parse(dict(status="ok",raw=" "),ds,f)[2]=="parse"

def predict(slot):
    test()
    lock()
    hashes={f:digest(P/f) for f in ("predict.py","evaluate.py","prepare.py","collect.py")}
    common=slot=="base"
    if not common:
        assert slot in scope()["arms"]
        mode,k=slot.split("_")
        db=old.corpus()
        previous=history(int(k)) if mode=="B2" and k in ("20","50") else {}
    rows=list(records(P/"pools.jsonl"))
    assert len(rows)==N
    data=[]
    origins=Counter()
    states=Counter()
    detail=Counter()
    evidence=hashlib.sha256()
    for row in rows:
        i=row["i"]
        base=row["s"]["F"]
        if common:
            obj=dict(i=i,s=row["s"])
        else:
            if i in previous:
                x=previous[i]
                src="history"
            elif row["blocked"]:
                x=dict(status="blocked",i=i)
                src="blocked"
            else:
                p=outpath(slot,i)
                assert p.exists() and p.with_suffix(".sent").exists(),"incomplete arm"
                x=json.loads(p.read_bytes())
                assert x["slot"]==slot
                src="new"
            assert x["i"]==i
            if src!="blocked":
                assert x["payload"]==sha(body(row,int(k),mode,db))
                if x["status"]=="ok":
                    assert x["finish"]=="stop" and x["model"]==old.MODEL
            evidence.update(pack(x))
            docs=row["c"][k]
            ans,status,why=parse(x,docs,base)
            assert len(ans)==len(set(ans))<=10 and set(ans)<=set(docs)
            obj=dict(i=i,s={slot:ans,slot+"S":ans if status=="ok" else base},state=status,origin=src,reason=why)
            origins[src]+=1
            states[status]+=1
            detail[why]+=1
        data.append(pack(obj))
    dest=P/f"pred_{slot}.jsonl"
    with dest.open("xb") as f:
        f.writelines(data)
    dest.chmod(0o400)
    receipt=dict(design=digest(P/"design.json"),stamp=now(),slot=slot,n=len(data),code=hashes,
        origins=origins,states=states,reasons=detail,evidence=evidence.hexdigest(),predictions=digest(dest))
    save(f"seal_{slot}.json",receipt)
    print(slot,receipt["stamp"],origins,states,detail,receipt["predictions"],flush=True)

if __name__=="__main__":
    for slot in sys.argv[1:]:
        predict(slot)
