"""Bound all open requests at peak price; keep final JSON only, never reasoning text."""
from pathlib import Path
from urllib.request import Request,build_opener
from urllib.error import HTTPError
import json,time,sys
from run import f,P,CARRY,read,pack,now,cfg
def reserve(body):
    z=json.loads(body)
    assert z["model"]=="deepseek-flash" and z["thinking"]=={"type":"enabled"} and "temperature" not in z
    assert z["reasoning_effort"]=="high" and z["max_tokens"]==6144 and not z.get("tools")
    return (len(body)+4096+4*z["max_tokens"])*2/1e6
def post(job,token):
    slot,i,body,hold=job
    path=f.J/(slot+"_"+str(i)+".json")
    assert not path.exists()
    path.with_suffix(".sent").touch(exist_ok=False)
    rec=dict(slot=slot,i=i,payload=f.sha(body),utc=now(),status="invalid",charge=hold)
    start=time.monotonic()
    try:
        req=Request(f.old.API,data=body,headers={"Content-Type":"application/json","Authorization":"Bearer "+token})
        with build_opener(f.api.NoRedirect).open(req,timeout=240) as resp:
            out=json.load(resp)
        c=out["choices"][0]
        u=out["usage"]
        a,b,h=u["prompt_tokens"],u["completion_tokens"],u.get("prompt_cache_hit_tokens",0)
        assert 0<=h<=a and b>=0
        cost=round((a-0.98*h+4*b)*f.api.rate(rec["utc"],now())/1e6,10)
        signal=bool(c["message"].get("reasoning_content")) or bool((u.get("completion_tokens_details") or {}).get("reasoning_tokens"))
        rec.update(model=out["model"],finish=c["finish_reason"],charge=cost,reasoning_signal=signal,
                   raw=c["message"].get("content") or "")
        if rec["model"]==cfg["model"]:
            rec["status"]="ok" if rec["finish"]=="stop" else "ended_"+str(rec["finish"])
    except HTTPError as err:
        rec["status"]="http_"+str(err.code)
    except Exception as err:
        rec["status"]=type(err).__name__
    rec["ms"]=round((time.monotonic()-start)*1000)
    tmp=path.with_suffix(".tmp")
    with tmp.open("xb") as w:
        w.write(pack(rec))
    tmp.chmod(0o400)
    tmp.rename(path)
    return rec
def configure():
    f.J=P/"calls"
    f.J.mkdir(exist_ok=True)
    f.CARRY=CARRY
    f.cap=lambda:read(P/"input_lock.json")["upper"]
    f.protection=reserve
    f.api.send=post
