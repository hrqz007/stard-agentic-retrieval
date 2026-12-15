"""Five-issue format-repair regression. Reuse any response whose exact input is unchanged."""
from adapter16 import *
from threadsafe16 import SafeLibrary
import pilot16 as old
import fcntl,math,sys
from concurrent.futures import ThreadPoolExecutor
ROOT=P/"repair"
ORIGINAL=P/"calls"
def metadata():
    source=read(P/"predictions.json")
    assert source["lock"]==hashfile(P/"pilot_lock.json")
    assert old.scope()==read(P/"pilot_lock.json")["scope"]
    assert all(hashfile(P/f"trace_{i}.json")==source["outcomes"][str(i)] for i in old.IDS)
    assert source["ledger"]["digest"]==digest(pack({p.name:hashfile(p) for p in sorted(ORIGINAL.glob("*.json"))}))
    return dict(scope={n:hashfile(P/n) for n in ("repair16.py","adapter16.py","threadsafe16.py","repair.md")},
                previous=hashfile(P/"predictions.json"),oldbill=source["ledger"],sample=old.IDS)
def reuse():
    seen={}
    for path in ORIGINAL.glob("*.json"):
        x=read(path)
        if not old.f.transport(x):
            key=(x["i"],x["payload"])
            assert key not in seen
            seen[key]=x
    return seen
class Gate(old.ChargeGate):
    def __init__(self,live,carry):
        super().__init__(live)
        self.used+=carry
        self.original=reuse()
    def issue(self,i,turn,body):
        r=self.original.get((i,digest(body)))
        if r:
            old.f.verifyrec(r,r["slot"],i,body)
            return r,"base"
        return super().issue(i,turn,body),"repair"

def play(i,q,db,gate):
    s=Session(q,db)
    errors=[]
    calls=[]
    for turn in range(1,LIMIT+3):
        b=s.request()
        rec,src=gate.issue(i,turn,b)
        piece=dict(source=src,slot=rec["slot"],payload=rec["payload"],thinking=rec["reasoning_signal"],fix=[])
        calls.append(piece)
        if rec["status"]!="ok":
            s.fallback(rec["status"])
            break
        try:
            obj,piece["fix"]=normalize_action(rec["raw"])
            s.act(obj)
        except Invalid as err:
            errors.append(dict(turn=turn,error=str(err)))
            if len(errors)>1 or turn==LIMIT+2:
                s.fallback("invalid")
                break
            s.error=str(err)
        if s.result is not None:
            break
    result=dict(qid=i,question=digest(q.encode()),calls=calls,errors=errors,**s.snapshot())
    path=ROOT/f"trace_{i}.json"
    if gate.live and not path.exists():
        save(path,result)
    assert result==read(path)
    print("replay",i,s.status,[x["tool"] for x in s.history],errors,len(s.result),flush=True)
    return result
def run(op):
    assert op in ("pin","pilot","verify")
    guard=(P/"guard").open("a")
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    tests()
    m=metadata()
    ROOT.mkdir(exist_ok=True)
    old.J=ROOT/"calls"
    old.J.mkdir(exist_ok=True)
    old.f.J=old.J
    db=SafeLibrary()
    qs=inputs()
    if op=="pin":
        assert old.ledger()["n"]==0
        cache=reuse()
        # Record the first diverging step, using only the existing responses.
        prefix={}
        for i in old.IDS:
            s=Session(qs[i],db)
            for turn in range(1,LIMIT+3):
                if s.result is not None:
                    break
                rec=cache.get((i,digest(s.request())))
                if rec is None:
                    break
                try:
                    z,repairs=normalize_action(rec["raw"])
                    s.act(z)
                except Invalid as err:
                    if s.error:
                        break
                    s.error=str(err)
            prefix[str(i)]=turn-1
        save(ROOT/"lock.json",dict(at=now(),scope=m,unchanged=prefix))
        print(now(),"replay prefixes",prefix,flush=True)
        return
    assert m==read(ROOT/"lock.json")["scope"]
    live=op=="pilot"
    assert not live or not (ROOT/"predictions.json").exists()
    carry=m["oldbill"]["spent"]+m["oldbill"]["reserve"]
    gate=Gate(live,carry)
    with ThreadPoolExecutor(max_workers=5) as pool:
        outcomes=list(pool.map(lambda i:play(i,qs[i],db,gate),old.IDS))
    bill=old.ledger()
    combined=carry+bill["spent"]+bill["reserve"]
    assert abs(gate.used-combined)<1e-9 and combined<3 and abs(gate.hold)<1e-7
    refs=Counter(t["source"] for r in outcomes for t in r["calls"])
    assert refs["repair"]==sum(n for k,n in bill["states"].items() if k in ("ok","ended_length"))
    doc=dict(lock=hashfile(ROOT/"lock.json"),extra=bill,combined=combined,usage=refs,
             total=old.CARRY+combined,outputs={str(i):hashfile(ROOT/f"trace_{i}.json") for i in old.IDS})
    if live:
        save(ROOT/"predictions.json",doc)
    assert doc==read(ROOT/"predictions.json")
    print(op,now(),combined,refs,flush=True)
if __name__=="__main__":
    assert len(sys.argv)==2
    run(sys.argv[1])
