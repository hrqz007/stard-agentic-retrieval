"""Bounded official DeepSeek requests; never retry a possibly charged call."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
from pathlib import Path
import sys
import fcntl
import time
import json
import os
import re
from evidence import P,BASE,API,STAGES,pack,sha,seal,inputs,corpus,make,receipt,validated

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None

def key():
    token=os.environ.get("DEEPSEEK_API_KEY")
    if not token:
        env=(BASE/"../../.env").read_text()
        token=re.search(r"(?m)^\s*(?:export\s+)?DEEPSEEK_API_KEY\s*=([^\n]+)",env)[1].strip().strip("\"'")
    if not token:
        raise RuntimeError("missing configuration")
    return token

def send(stage,v,db,token):
    i=v["i"]
    path=receipt(stage,i)
    payload=pack(make(stage,v,db))
    h=sha(payload)
    if path.exists():
        saved=json.loads(path.read_text())
        if saved["payload"]!=h:
            raise RuntimeError("cache mismatch")
        return saved
    assert len(payload)<=24000
    path.with_suffix(".sent").touch(exist_ok=False)
    t=time.monotonic()
    row=dict(i=i,stage=stage,payload=h,utc=datetime.now(timezone.utc).isoformat(),status="invalid")
    try:
        req=Request(API,data=payload,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        with build_opener(NoRedirect).open(req,timeout=38) as response:
            remote=json.load(response)
        x=remote["choices"][0]
        row.update(model=remote["model"],finish=x["finish_reason"],usage=remote["usage"])
        answer=x["message"]["content"]
        row["raw"]=answer
        if row["finish"]=="stop":
            row.update(result=validated(stage,v,answer),status="ok")
    except HTTPError as err:
        row["status"]="http_"+str(err.code)
    except Exception as err:
        row["status"]=type(err).__name__
    row["ms"]=round((time.monotonic()-t)*1000,3)
    tmp=path.with_suffix(".tmp")
    tmp.write_bytes(pack(row))
    tmp.replace(path)
    return row

def estimate(rows):
    fees=0
    for r in rows:
        h=r.get("usage",{})
        hit=h.get("prompt_cache_hit_tokens",0)
        fees+=(h.get("prompt_tokens",0)-0.98*hit+4*h.get("completion_tokens",0))/1e6
    return fees

def main():
    stage=sys.argv[1]
    limit=int(sys.argv[2])
    assert stage in STAGES and 0<limit<=835 and __debug__
    lock=(P/"receipts"/".lock").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    spec=json.loads((P/"inputs.json").read_text())
    assert sha((P/"evidence.py").read_bytes())==spec["code"] and sha((P/"protocol.md").read_bytes())==spec["protocol"]
    seal(P/"invoke.sha256",(sha(Path(__file__).read_bytes())+"\n").encode())
    items=inputs()
    assert sha(b"".join(pack(v) for v in items.values()))==spec["inputs"]
    db=corpus()
    if stage=="rank":
        queue=[v for v in items.values() if len(v["pool"])>10]
    else:
        request_file=P/f"{stage}_queue.json"
        assert sha(request_file.read_bytes())==(P/f"{stage}_queue.sha256").read_text().strip()
        queue=[dict(items[i],blind=pair) for i,pair in json.loads(request_file.read_text())]
        assert all(set(v["blind"])<=set(v["pool"]) for v in queue)
    assert len({v["i"] for v in queue})==len(queue)<=835
    queue=queue[:limit]
    print(stage,"queue",len(queue),flush=True)
    earlier=estimate([json.loads(p.read_text()) for p in (P/"receipts").glob("*.json")
                      if not p.name.startswith(stage+"_")])
    result=[]
    token=key()
    with ThreadPoolExecutor(max_workers=12) as pool:
        for j in range(0,len(queue),36):
            if earlier+estimate(result)>=5.0:
                raise RuntimeError("pause: cumulative off-peak estimate")
            result.extend(pool.map(lambda v:send(stage,v,db,token),queue[j:j+36]))
            counts=Counter(r["status"] for r in result)
            if j%108==0 or len(result)==len(queue):
                print(stage,len(result),dict(counts),round(estimate(result),5),flush=True)
            if any(k in counts for k in ["http_401","http_402","http_403"]) or len(result)-counts["ok"]>max(6,len(result)*0.06):
                raise RuntimeError("pause: review failed receipts")
    print(stage,"tokens",sum(x.get("usage",{}).get("prompt_tokens",0) for x in result),
          sum(x.get("usage",{}).get("completion_tokens",0) for x in result),
          dict(Counter(x.get("model") for x in result)),flush=True)
if __name__=="__main__":
    main()
