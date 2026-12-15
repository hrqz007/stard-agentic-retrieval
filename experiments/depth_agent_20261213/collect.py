"""One paid call per question and depth. Lock continuation before the next depth."""
import fcntl
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import datetime
import json
import sys
import time
from urllib.request import Request,build_opener
from urllib.error import HTTPError
from depth import P,OLD,K,old,sha,digest,cost,pin,make,dataset,decode,pack,seal,path

assert digest(OLD/"invoke.py")=="37c367a2dc83ad770df56b972e5bb950c710d48014c050aa313bb41679cf1779"
from invoke import key,NoRedirect

def send(v,k,db,token):
    i=v["i"]
    file=path(k,i)
    payload=pack(make(k,v,db))
    h=sha(payload)
    if file.exists():
        out=json.loads(file.read_bytes())
        assert (out["i"],out["k"],out["payload"])==(i,k,h)
        return out
    assert len(payload)<55000
    file.with_suffix(".sent").touch(exist_ok=False)
    t=time.monotonic()
    out=dict(i=i,k=k,payload=h,status="invalid",utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    try:
        req=Request(old.API,data=payload,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        with build_opener(NoRedirect).open(req,timeout=55) as resp:
            obj=json.load(resp)
        c=obj["choices"][0]
        out.update(model=obj["model"],usage=obj["usage"],finish=c["finish_reason"],raw=c["message"]["content"])
        if c["finish_reason"]=="stop":
            out["status"]="ok"
    except HTTPError as err:
        out["status"]="http_"+str(err.code)
    except Exception as err:
        out["status"]=type(err).__name__
    out["ms"]=round((time.monotonic()-t)*1000,2)
    tmp=file.with_suffix(".tmp")
    tmp.write_bytes(pack(out))
    tmp.replace(file)
    return out

def wave(k,items,db,token,limit):
    before=K[K.index(k)-1] if k!=10 else None
    active={v["i"] for v in items}
    if before is not None:
        snapshot=json.loads((P/f"step{before}.json").read_bytes())
        active=set(snapshot["continue"])
    basecost=sum(cost(json.loads(f.read_bytes()))[-1] for f in (P/"receipts").glob("*.json")
                 if not f.name.startswith(f"k{k}_"))
    rows=[]
    errors=Counter()
    flags=Counter()
    schedule=[]
    records=[]
    spend=0.0
    with ThreadPoolExecutor(max_workers=20) as pool:
        for j in range(0,limit,60):
            batch=items[j:min(j+60,limit)]
            if basecost+spend>=24.5:
                raise RuntimeError("budget checkpoint")
            for v,r in zip(batch,pool.map(lambda x:send(x,k,db,token),batch)):
                rows.append(r)
                spend+=cost(r)[-1]
                ds,flag,valid=decode(k,v,r)
                flags[flag]+=1
                errors[valid]+=1
                records.append(dict(i=v["i"],ds=ds,flag=flag,state=valid,usage=cost(r),ms=r["ms"]))
                if v["i"] in active and k!=50 and flag!="FULL":
                    schedule.append(v["i"])
            if j%240==0 or len(rows)==limit:
                print(k,len(rows),dict(flags),dict(errors),"spent",round(basecost+spend,4),flush=True)
            http=sum(x["status"]!="ok" for x in rows)
            if http>max(4,len(rows)*0.04) or len(rows)-errors["ok"]>max(6,len(rows)*0.25):
                raise RuntimeError("stop to check format or connection")
    if len(rows)!=1235:
        return
    buf=b"".join(pack(d) for d in records)
    seal(P/f"rank{k}.jsonl",buf)
    meta=dict(k=k,n=len(rows),signals=flags,validation=errors,visited=len(active),
              stopped=len(active)-len(schedule),cost=round(spend,7),ranking=sha(buf),
              raw=sha(b"".join(pack(r) for r in rows)))
    seal(P/f"step{k}.json",pack(dict(meta,**{"continue":schedule})))
    print("locked",k,meta["visited"],meta["stopped"],len(schedule),meta["ranking"],flush=True)

def main():
    assert __debug__
    lock=(P/"receipts"/".lock").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    seal(P/"collector.sha256",(digest(P/"collect.py")+"\n").encode())
    items=dataset()
    pin(items)
    db=old.corpus()
    token=key()
    for s in sys.argv[1:]:
        k,limit=map(int,s.split(":"))
        assert k in K and limit in (6,1235)
        wave(k,items,db,token,limit)
if __name__=="__main__":
    main()
