"""V1.3: frozen resources and an independent, bounded API journal. Never imports labels."""
from pathlib import Path
import json,sys,math,re,time,fcntl,hashlib,os
from concurrent.futures import ThreadPoolExecutor
from collections import Counter,defaultdict
P=Path(__file__).resolve().parent
B=P.parent
V=B/"stard_recovery_1543_20261214"
sys.path.insert(0,str(V))
import recover as core
from recover import now,old,api,pack,sha,records,N,filehash,depth,prior_decode

url=old.API.removesuffix("/chat/completions")+"/user/balance"
assert url=="https://api.deepseek.com/user/balance"
def checkcash():
    req=api.Request(url,headers={"Authorization":"Bearer "+api.key()})
    with api.build_opener(api.NoRedirect).open(req,timeout=15) as response:
        b=json.load(response)
    assert b["is_available"]
    return float(next(v["total_balance"] for v in b["balance_infos"] if v["currency"]=="CNY"))
J=P/"calls"
J.mkdir(exist_ok=True)
CARRY=64.8703858
LIMIT=99.0
assert __debug__ and N==1543
assert old.MODEL=="deepseek-flash" and old.OPTIONS["thinking"]=={"type":"disabled"}
assert old.API=="https://api.deepseek.com/chat/completions"
KNOWN="8c37b1d01a236565b41061a11c05a2b0a16159e7659a5792867101ecc7b0274e"
def read(n):
    return json.loads((P/n).read_bytes())
def rows(n):
    return list(records(P/n))
def save(n,x,lines=False):
    f=P/n
    with f.open("xb") as h:
        if lines:
            h.writelines(map(pack,x))
        else:
            h.write(pack(x))
        h.flush()
        os.fsync(h.fileno())
    f.chmod(0o400)
    return filehash(f)
def pins():
    assert filehash(V/"FINAL.sha256")==KNOWN
    for ln in (V/"FINAL.sha256").read_text().splitlines():
        h,n=ln.split()
        assert filehash(V/n)==h,n
    core.pins()
    r=core.read("network_done.json")
    assert r["unresolved"]==0 and r["ledger"]==CARRY
    assert filehash(P/"prompts.json")=="1740def61fe92ff9dd2584e91796a3eb29f8e55acde55bfaada57da71d2d1faf"
    assert filehash(P/"plan.md")=="60c5c7df81301d85a2ea09ab66772b3ba6096c72a6795e5bfe91d317cb7519eb"
def guard():
    z=(P/"guard").open("a")
    fcntl.flock(z,fcntl.LOCK_EX|fcntl.LOCK_NB)
    return z
def initial():
    vs=core.fill(core.dataset())
    for v,y in zip(vs,records(V/"complete.jsonl"),strict=True):
        assert v["i"]==y["i"]
        v["first"]=y["p"]["K"]["ids"]
        v["base"]=y["p"]
    for i,c in core.read("reretrieval.json")["pools"].items():
        vs[int(i)].update(c)
    assert all(v["i"]==i and not v["blocked"] and set(v["first"])<=set(v["c"]["50"]) for i,v in enumerate(vs))
    return vs
def receipt(n):
    return json.loads(n.read_bytes())
def transport(x):
    return core.network(x) or x["status"] in {"http_429","SSLError","RemoteDisconnected","http_525","http_526","TimeoutError"}
def bill():
    files=sorted(J.glob("*.json"))
    assert {f.stem for f in files}=={f.stem for f in J.glob("*.sent")},"unconfirmed send, stop"
    known=Counter()
    reserve=Counter()
    counts=Counter()
    for f in files:
        x=receipt(f)
        assert f.stem==x["slot"]+"_"+str(x["i"])
        s=x["slot"].split("-")[0]
        counts[s+"/"+x["status"]]+=1
        (known if "finish" in x else reserve)[s]+=x["charge"]
    return dict(count=len(files),spent=known,held=reserve,states=counts,total=CARRY+sum(known.values())+sum(reserve.values()))
def trail(stage):
    return sha(pack({p.name:filehash(p) for p in sorted(J.glob(stage+"-*.json"))}))
def verifyrec(x,s,i,b):
    assert x["slot"]==s and x["i"]==i and sha(b)==x["payload"]
    if not transport(x):
        assert x["status"] in ("ok","ended_length") and x["model"]==old.MODEL,(s,i,x["status"])
        assert x["finish"] in ("length","stop")
def findjob(tag,i,b):
    for j in range(1,5):
        s=f"{tag}-{j}"
        f=J/f"{s}_{i}.json"
        if not f.exists():
            assert not f.with_suffix(".sent").exists()
            return None,s
        x=receipt(f)
        verifyrec(x,s,i,b)
        if not transport(x):
            return x,s
    raise RuntimeError(("network blocked",tag,i))
def resolved(tag,i,b):
    x,_=findjob(tag,i,b)
    assert x is not None
    return x
def fee(x):
    return round(x,6)
def protection(b):
    spec=json.loads(b)
    assert spec["model"]==old.MODEL and spec["thinking"]["type"]=="disabled"
    assert spec["temperature"]==0 and "tools" not in spec
    return (len(b)+4096+4*spec["max_tokens"])*2/1e6
def cap():
    return min(LIMIT,read("lock.json")["upper"])
def runjobs(tag,jobs,threads,live=True):
    jobs=list(jobs)
    assert len(set(i for i,b in jobs))==len(jobs)
    ledger=bill()["total"]
    assert ledger<cap()
    todo=[]
    for i,b in jobs:
        x,s=findjob(tag,i,b)
        if x is None:
            todo.append((s,i,b,protection(b)))
    if not live:
        assert not todo
        return
    print(now(),tag,"planned",len(jobs),"pending",len(todo),"ledger",fee(ledger),flush=True)
    if not todo:
        return
    assert 1<=threads<=40
    key=api.key()
    assert checkcash()>cap()-ledger+.3, "balance changed"
    api.CACHE=J
    done=bad=0
    try:
        # Count all open reservations against the ceiling, including failed transports.
        while todo:
            retry=[]
            from concurrent.futures import wait,FIRST_COMPLETED
            pending={}
            hold=0.
            pos=0
            interrupted=False
            with ThreadPoolExecutor(max_workers=threads) as pool:
                while pos<len(todo) or pending:
                    if (P/"STOP").exists() or bad>max(6,done*.045):
                        interrupted=True
                    while not interrupted and pos<len(todo) and len(pending)<threads:
                        work=todo[pos]
                        if ledger+hold+work[3]>=cap()-.05:
                            break
                        pending[pool.submit(api.send,work,key)]=work
                        hold+=work[3]
                        pos+=1
                    if not pending:
                        raise RuntimeError(("stop/budget",pos,done,bad,ledger))
                    for future in wait(pending,return_when=FIRST_COMPLETED)[0]:
                        s,i,b,res=pending.pop(future)
                        x=future.result()
                        hold-=res
                        ledger+=x["charge"]
                        assert 0<=x["charge"]<=res and ledger+hold<cap()
                        verifyrec(x,s,i,b)
                        done+=1
                        if transport(x):
                            bad+=1
                            _,s2=findjob(tag,i,b)
                            retry.append((s2,i,b,res))
                        if done%200==0:
                            print(now(),tag,done,"network",bad,"ledger",fee(ledger),flush=True)
            assert not interrupted
            todo=retry
            if retry:
                print(now(),"network replay",len(todo),flush=True)
                threads=min(4,threads)
                time.sleep(4)
    finally:
        api.CACHE=V/"calls"
    assert math.isclose(bill()["total"],ledger,abs_tol=1e-6)
    print(now(),tag,"complete",done,"network",bad,fee(ledger),flush=True)
