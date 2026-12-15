"""Only dispatch new, signed pool requests. No train labels in this process."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from urllib.request import Request,build_opener
from urllib.error import HTTPError
import datetime
import fcntl
import sys
import time
from design import P,pack,seal,digest,checked,sha,json,old,dataset,payload
from depth import OLD,cost
assert digest(OLD/"invoke.py")=="37c367a2dc83ad770df56b972e5bb950c710d48014c050aa313bb41679cf1779"
from invoke import key,NoRedirect
PLAN="b69cc9a891c3fad4d52273152101c84455711d956dbf0380eeb200e101a3300b"

def inputs():
    cfg=json.loads(checked(P/"plan.json",PLAN))
    for f,h in cfg["files"].items():
        assert digest(P/f)==h,f
    return list(map(json.loads,(P/"jobs.jsonl").open()))

def receipt(h):
    return P/"receipts"/(h+".json")

def transmit(job,body,token):
    h=job["hash"]
    file=receipt(h)
    assert len(body)==job["size"] and len(body)<55000 and sha(body)==h
    if file.exists():
        ans=json.loads(file.read_bytes())
        assert ans["payload"]==h and ans["i"]==job["i"]
        return ans
    file.with_suffix(".sent").touch(exist_ok=False)
    t=time.monotonic()
    out=dict(i=job["i"],payload=h,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),status="invalid")
    try:
        req=Request(old.API,data=body,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        with build_opener(NoRedirect).open(req,timeout=55) as resp:
            obj=json.load(resp)
        choice=obj["choices"][0]
        out.update(model=obj["model"],usage=obj["usage"],finish=choice["finish_reason"],raw=choice["message"]["content"])
        if out["model"]==old.MODEL and out["finish"]=="stop":
            out["status"]="ok"
    except HTTPError as exc:
        out["status"]="http_"+str(exc.code)
    except Exception as exc:
        out["status"]=type(exc).__name__
    out["ms"]=round((time.monotonic()-t)*1000,2)
    tmp=file.with_suffix(".tmp")
    tmp.write_bytes(pack(out))
    tmp.replace(file)
    return out

def run():
    assert __debug__
    lock=(P/"receipts"/".lock").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    seal(P/"dispatch.sha256",(digest(P/"dispatch.py")+"\n").encode())
    rows=inputs()
    start,stop=map(int,sys.argv[1:])
    assert 0<=start<stop<=len(rows)
    assert all(receipt(r["hash"]).is_file() for r in rows[:start])
    queries={v["i"]:v["q"] for v in dataset()}
    db=old.corpus()
    token=key()
    signals=Counter()
    oldfiles=list((P/"receipts").glob("*.json"))
    assert len(oldfiles)==len(list((P/"receipts").glob("*.sent")))==start
    paid=sum(cost(json.loads(f.read_bytes()))[-1] for f in oldfiles)
    def one(job):
        body=payload(job["i"],queries[job["i"]],job["ds"],db)
        return transmit(job,body,token)
    with ThreadPoolExecutor(max_workers=18) as pool:
        for j in range(start,stop,54):
            if paid>=11.4:
                raise RuntimeError("budget stop")
            batch=rows[j:min(j+54,stop)]
            rs=list(pool.map(one,batch))
            for r in rs:
                paid+=cost(r)[-1]
                signals[r["status"]]+=1
            print("end",j+len(batch),dict(signals),"cny",round(paid,6),flush=True)
            if any(r["status"]!="ok" for r in rs):
                raise RuntimeError("check server response before continuing")
    if stop==len(rows):
        agg=sha(b"".join(receipt(r["hash"]).read_bytes() for r in rows))
        data=dict(plan=PLAN,dispatch=digest(P/"dispatch.py"),receipts=agg,n=len(rows),estimated=round(paid,7))
        seal(P/"received.json",pack(data))
        print(data,digest(P/"received.json"))

if __name__=="__main__":
    run()
