"""Cloud I/O, no storage of reasoning text. All API calls have single-use flags."""
from freeze import *
import time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

def blob(name):
    if name=="qrels.dev.tsv":
        assert (P/"predicted.json").exists()
    h,n=files[name]
    dest=P/"data"/name
    urls=[f"https://api.github.com/repos/oneal2000/STARD/git/blobs/{h}",
          f"https://raw.githubusercontent.com/oneal2000/STARD/{commit}/data/example/{name}"]
    for i,url in enumerate(urls):
        try:
            if dest.exists():
                b=dest.read_bytes()
            else:
                req=urllib.request.Request(url,headers={"Accept":"application/vnd.github.raw+json"})
                with urllib.request.urlopen(req,timeout=30) as r:
                    b=r.read(n+1)
            assert len(b)==n and hashlib.sha1(f"blob {n}\0".encode()+b).hexdigest()==h
            seal(dest,b)
            return b.decode("utf-8-sig").splitlines()
        except Exception:
            if i or dest.exists():
                raise
def expense():
    return math.fsum(cost(json.loads(p.read_bytes()))[3] for d in ["rewrites","agent_calls","rerank_calls","high_calls"] for p in (P/d).glob("*.json"))
def batch(label,items,fn,threads=16):
    print(label,len(items),now(),flush=True)
    seq=[]
    with ThreadPoolExecutor(max_workers=threads) as pool:
        for j in range(0,len(items),48):
            if expense()>=11.7:
                raise RuntimeError("paused for cost review")
            seq.extend(pool.map(fn,items[j:j+48]))
            if len(seq)%144==0 or len(seq)==len(items):
                print(label,len(seq),round(expense(),4),now(),flush=True)
    return seq
def higher(body):
    obj=json.loads(body)
    assert obj.pop("temperature")==0
    obj.update(thinking={"type":"enabled"},reasoning_effort="high",max_tokens=8192)
    return pack(obj)
def high(body,file,i,token):
    assert not file.exists() and len(body)<55000
    file.with_suffix(".sent").touch(exist_ok=False)
    t=time.monotonic()
    rec=dict(i=i,stage="high",payload=sha(body),status="invalid",utc=now())
    try:
        req=ag.Request(old.API,data=body,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
        with ag.build_opener(ag.NoRedirect).open(req,timeout=210) as resp:
            obj=json.load(resp)
        c=obj["choices"][0]
        rec.update(model=obj["model"],usage=obj["usage"],finish=c["finish_reason"],raw=c["message"].get("content") or "")
        if rec["model"]==old.MODEL and rec["finish"]=="stop":
            rec["status"]="ok"
    except urllib.error.HTTPError as e:
        rec["status"]="http_"+str(e.code)
    except Exception as e:
        rec["status"]=type(e).__name__
    rec["ms"]=round(1000*(time.monotonic()-t),2)
    tmp=file.with_suffix(".tmp")
    tmp.write_bytes(pack(rec))
    tmp.replace(file)
    return rec
def call(i,body,rel,token):
    file=P/rel
    if file.exists():
        r=read(rel)
    elif token is None:
        raise ValueError("missing receipt")
    elif rel.startswith("high_calls/"):
        r=high(body,file,i,token)
    else:
        r=ag.exchange_api(body,file,i,token,"rank")
    assert file.with_suffix(".sent").exists() and r["i"]==i and r["payload"]==sha(body)
    return r
def rewrite(v,token):
    i,q=v["i"],v["q"]
    if v["blocked"]:
        return dict(i=i,r=q,status="blocked")
    body=json.dumps(dict(**cfg["settings"],messages=[dict(role="system",content=cfg["system"]),
                    dict(role="user",content=q)])).encode()
    rec=call(i,body,f"rewrites/q{i}.json",token)
    reply=(rec.get("raw") or "").strip()
    ok=rec["status"]=="ok" and 3<=len(reply)<=250 and "\n" not in reply and re.search("[一-鿿]",reply)
    return dict(i=i,r=reply if ok else q,status="ok" if ok else "fallback")
def action(v,db,token):
    z=v["z"]
    if v["blocked"]:
        return dict(i=v["i"],end="blocked",trace=[],docs=z["Joint"]),[]
    # Replay a completed action; never re-send an uncertain request.
    first=P/"agent_calls"/("q%d_0.json"%v["i"])
    return ag.decide(z,v,db,None if first.exists() else token)
def parse(rec,ds,f):
    if rec["status"]!="ok":
        return f,"fallback"
    try:
        t=json.loads(rec["raw"])["top"]
        if not isinstance(t,list) or len(t)!=min(10,len(ds)) or any(type(j)!=int for j in t):
            return f,"fallback"
        ans=decode(rec["raw"],ds,f)
        valid=len(set(t))==len(t) and all(101<=j<101+len(ds) for j in t)
        return ans,"ok" if valid else "repair"
    except (KeyError,ValueError,TypeError):
        return f,"fallback"
def spec(v,m,ds,db):
    body=six.payload(v["i"],v["q"],ds,db)
    if m=="High":
        body=higher(body)
    folder="high_calls" if m=="High" else "rerank_calls"
    return body,"%s/q%d_%s.json"%(folder,v["i"],sha(body))
