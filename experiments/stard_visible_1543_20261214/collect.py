"""Bounded cloud reranking with byte-identical historical reuse, no label access."""
from prepare import *
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from urllib.request import Request,build_opener
from urllib.error import HTTPError
from invoke import NoRedirect,key
import fcntl, time, datetime, os
CACHE=P/"calls"
SLOTS=("B2_20","B2_50","B3_50","B3_20","B2_100","B3_100","B2_200","B3_200","B2_500","B3_500")
assert old.API=="https://api.deepseek.com/chat/completions"
assert old.MODEL=="deepseek-flash"
assert digest(P/"design.json")=="17405b7c3506103307f5ce22d063f1b15d37c2513594501cdc79c9f08c5610de"

def setup(arms,limit):
    assert arms in (0,2,3,10) and 0<=limit<=300
    lock()
    save("scope.json",dict(arms=SLOTS[:arms],limit=limit,start=now(),design=digest(P/"design.json"),
         code={f:digest(P/f) for f in ("collect.py","prepare.py","predict.py","evaluate.py")}))
    CACHE.mkdir(exist_ok=True)

def scope():
    a=read("scope.json")
    assert a["design"]==digest(P/"design.json")
    for f,h in a["code"].items():
        assert digest(P/f)==h
    return a

def outpath(slot,i):
    return CACHE/f"{slot}_{i}.json"

def send(job,token):
    slot,i,payload,hold=job
    path=outpath(slot,i)
    assert not path.exists() and len(payload)<800000
    path.with_suffix(".sent").touch(exist_ok=False)
    x=dict(i=i,slot=slot,payload=sha(payload),utc=now(),status="invalid",charge=hold)
    start=time.monotonic()
    try:
        req=Request(old.API,data=payload,headers={"Content-Type":"application/json","Authorization":"Bearer "+token})
        with build_opener(NoRedirect).open(req,timeout=240) as r:
            result=json.load(r)
        c=result["choices"][0]
        x.update(model=result["model"],finish=c["finish_reason"],raw=c["message"].get("content") or "")
        u=result["usage"]
        # Ledger only: no usage or billing figures enter the research tables.
        p,n,hit=u["prompt_tokens"],u["completion_tokens"],u.get("prompt_cache_hit_tokens",0)
        assert 0<=hit<=p and n>=0
        x["charge"]=round((p-0.98*hit+4*n)*rate(x["utc"],now())/1e6,10)
        if x["model"]==old.MODEL:
            x["status"]="ok" if x["finish"]=="stop" else "ended_"+str(x["finish"])
    except HTTPError as e:
        x["status"]="http_"+str(e.code)
    except Exception as e:
        x["status"]=type(e).__name__
    x["ms"]=round((time.monotonic()-start)*1000)
    tmp=path.with_suffix(".tmp")
    with tmp.open("xb") as f:
        f.write(pack(x))
    tmp.chmod(0o400)
    tmp.rename(path)
    return x

def rate(*times):
    dt=[datetime.datetime.fromisoformat(t).astimezone(datetime.timezone(datetime.timedelta(hours=8))) for t in times]
    if dt[0].date()!=dt[-1].date() or (dt[-1]-dt[0]).total_seconds()>900:
        return 2
    return 2 if any(9<=x.hour<12 or 14<=x.hour<18 for x in dt) else 1

def tasks(slot,rows,db):
    mode,ds=slot.split("_")
    k=int(ds)
    prev=history(k) if mode=="B2" and k in (20,50) else {}
    seen=0
    # Hash order independent of question and all relevance data.
    for row in sorted(rows,key=lambda x:sha(f"order11:{x['i']}".encode())):
        i=row["i"]
        if i in prev or row["blocked"]:
            continue
        payload=body(row,k,mode,db)
        file=outpath(slot,i)
        if file.exists():
            x=json.loads(file.read_bytes())
            assert (x["slot"],x["i"],x["payload"])==(slot,i,sha(payload))
            seen+=1
            continue
        assert not file.with_suffix(".sent").exists()
        # Reserve both output and a deliberately loose UTF-8 input bound at peak rates.
        hold=(len(payload)+2048+4*json.loads(payload)["max_tokens"])*2/1e6
        yield slot,i,payload,hold

def run(threads,upto,seconds):
    assert 1<=threads<=96 and 1<=seconds<=3200
    guard=(P/"guard").open("a")
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    lock()
    cfg=scope()
    assert upto in cfg["arms"]
    sent={f.stem for f in CACHE.glob("*.sent")}
    assert sent=={f.stem for f in CACHE.glob("*.json")},"ambiguous prior call; do not repeat"
    spent=sum(json.loads(f.read_bytes())["charge"] for f in CACHE.glob("*.json"))
    rows=list(records(P/"pools.jsonl"))
    db=old.corpus()
    token=key()
    deadline=time.monotonic()+seconds
    for slot in cfg["arms"][:cfg["arms"].index(upto)+1]:
        gen=tasks(slot,rows,db)
        job=next(gen,None)
        results=Counter()
        futures={}
        pause=None
        with ThreadPoolExecutor(max_workers=threads) as pool:
            while job or futures:
                if (P/"STOP").exists() or time.monotonic()>deadline:
                    pause="checkpoint"
                while job and not pause and len(futures)<threads:
                    if spent+sum(futures.values())+job[3]>cfg["limit"]-.02:
                        break
                    futures[pool.submit(send,job,token)]=job[3]
                    job=next(gen,None)
                if not futures:
                    pause=pause or "ledger_limit"
                    break
                done,_=wait(futures,return_when=FIRST_COMPLETED)
                for fut in done:
                    x=fut.result()
                    hold=futures.pop(fut)
                    spent+=x["charge"]
                    results[x["status"]]+=1
                    n=sum(results.values())
                    if x["charge"]>hold or x["status"] in ("invalid","http_401","http_402","http_403") or n-results["ok"]>max(5,.06*n):
                        pause="api_check"
                    if n%100==0:
                        print(now(),slot,n,dict(results),round(spent,3),flush=True)
        print(now(),slot,pause or "complete",dict(results),round(spent,4),flush=True)
        if pause:
            return

if __name__=="__main__":
    if sys.argv[1]=="setup":
        setup(int(sys.argv[2]),float(sys.argv[3]))
    elif sys.argv[1]=="run":
        run(int(sys.argv[2]),sys.argv[3],int(sys.argv[4]))
    else:
        raise ValueError("use setup or run")
