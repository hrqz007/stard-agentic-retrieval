"""E16-R. Ten selected cases only; immutable request receipts, no label I/O."""
from agent import *
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from collections import Counter
import time,math,fcntl

CLIENT=B/"stard_fulljudge_1543_20261214"
assert sha(CLIENT/"FINAL.sha256")=="3e885d81a1665344fd526b52a840e669e1fef0260b1e7cb9ce92d461375241fd"
manifest={n:h for h,n in (z.split() for z in (CLIENT/"FINAL.sha256").read_text().splitlines())}
for file in ("api15.py","run.py"):
    assert sha(CLIENT/file)==manifest[file]
sys.path.insert(0,str(CLIENT))
import api15
from api15 import f

DIR=ROOT/"calls"
DIR.mkdir(exist_ok=True)
f.J=DIR
UPPER=3.0
assert sha(PREV/"repair/predictions.json")==prior["repair/predictions.json"]
CARRY=math.ceil(100*read(PREV/"repair/predictions.json")["total"])/100
assert CARRY==91.58 and CARRY+UPPER<200
CORRECT=2
TURNS=3*LIMIT+CORRECT

def protocol():
    return dict(ids=IDS,seed=SEED,excluded=sample(),max_fee=UPPER,carry=CARRY,correct=CORRECT,
        previous=MANIFEST,src={n:sha(ROOT/n) for n in ("agent.py","prompts.json","test_agent.py","trial.py","protocol.md")},
        client=manifest["api15.py"],index=prior["index.json"])

def bill():
    files=sorted(DIR.glob("*.json"))
    assert not list(DIR.glob("*.tmp")) and {p.stem for p in files}=={p.stem for p in DIR.glob("*.sent")}
    data=[]
    for p in files:
        a=read(p)
        assert p.stem==a["slot"]+"_"+str(a["i"]) and a["i"] in IDS and a["charge"]>=0
        data.append(a)
    spent=math.fsum(a["charge"] for a in data if "finish" in a)
    reserve=math.fsum(a["charge"] for a in data if "finish" not in a)
    assert spent+reserve<UPPER
    return dict(states=Counter(a["status"] for a in data),count=len(data),spent=spent,reserve=reserve,
        total=CARRY+spent+reserve,signal=sum(bool(a.get("reasoning_signal")) for a in data),
        digest=digest(pack({p.name:sha(p) for p in files})))

class Gate:
    def __init__(self,live):
        self.live=live
        self.mutex=Lock()
        ledger=bill()
        self.used=ledger["spent"]+ledger["reserve"]
        self.hold=0.
        if live:
            assert f.checkcash()>UPPER+.50
            self.auth=f.api.key()
    def send(self,i,turn,body):
        assert i in IDS and 1<=turn<=TURNS and len(body)<350000
        charge=api15.reserve(body)
        for attempt in range(1,5):
            slot=f"turn{turn}-{attempt}"
            path=DIR/f"{slot}_{i}.json"
            if path.exists():
                x=read(path)
            else:
                assert self.live and not path.with_suffix(".sent").exists()
                if attempt>1:
                    time.sleep(2)
                with self.mutex:
                    if self.used+self.hold+charge>=UPPER-.02:
                        raise RuntimeError("fee limit")
                    self.hold+=charge
                x=api15.post((slot,i,body,charge),self.auth)
                with self.mutex:
                    self.used+=x["charge"]
                    self.hold-=charge
                    assert 0<=x["charge"]<=charge and self.used+self.hold<UPPER
            f.verifyrec(x,slot,i,body)
            if not f.transport(x):
                return x
        raise RuntimeError(("unresolved",i,turn))

def play(i,question,db,gate):
    s=Reviewed(question,db)
    log=[]
    errors=[]
    for turn in range(1,TURNS+1):
        body=s.request()
        x=gate.send(i,turn,body)
        r=dict(slot=x["slot"],phase=s.phase(),payload=x["payload"],normalized=[])
        log.append(r)
        if x["status"]!="ok":
            s.abstain(x["status"])
        else:
            try:
                obj,r["normalized"]=normalize_action(x["raw"])
                s.act(obj)
            except Invalid as err:
                errors.append(dict(turn=turn,phase=s.phase(),error=str(err)))
                if len(errors)>CORRECT:
                    s.abstain("invalid")
                else:
                    s.error=str(err)
        if s.result is not None:
            break
    if s.result is None:
        s.abstain("cap")
    if s.result:
        assert s.checks[-1]["decision"]=="submit"
        assert s.result==[s.ids[k] for k in s.checks[-1]["refs"] if k in s.open]
    out=dict(qid=i,question=digest(question.encode()),calls=log,errors=errors,**s.snapshot())
    path=ROOT/f"trace_{i}.json"
    if gate.live and not path.exists():
        save(path,out)
    assert out==read(path)
    print(i,s.status,[x["tool"] for x in s.history],[v["decision"] for v in s.checks],
          "calls",len(log),"errors",len(errors),"auto",sum(len(v["auto"]) for v in s.checks),flush=True)
    return out

def run(op):
    assert op in ("lock","pilot","verify")
    guard=(ROOT/"guard").open("a")
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    qs=inputs()
    db=SafeLibrary()
    cfg=protocol()
    pins={str(i):digest(qs[i].encode()) for i in IDS}
    lock=ROOT/"lock.json"
    seal=ROOT/"sealed.json"
    if op=="lock":
        from test_agent import test
        test(db)
        assert bill()["count"]==0 and not seal.exists()
        cash=f.checkcash()
        assert cash>UPPER+.5
        save(lock,dict(at=now(),config=cfg,pins=pins,before=cash))
        for n in cfg["src"]:
            (ROOT/n).chmod(0o400)
        print(now(),IDS,"limit",UPPER,sha(lock))
        return
    live=op=="pilot"
    assert (not seal.exists()) if live else seal.exists()
    assert read(lock)["config"]==cfg and read(lock)["pins"]==pins
    if not live:
        def disabled(*args):
            raise RuntimeError("offline")
        api15.post=disabled
    gate=Gate(live)
    with ThreadPoolExecutor(max_workers=5) as pool:
        items=list(pool.map(lambda i:play(i,qs[i],db,gate),IDS))
    b=bill()
    assert abs(gate.hold)<1e-8 and abs(gate.used+CARRY-b["total"])<1e-8
    assert sum(len(t["calls"]) for t in items)==sum(b["states"][n] for n in ["ok","ended_length"])
    done=dict(lock=sha(lock),bill=b,outcomes={str(i):sha(ROOT/f"trace_{i}.json") for i in IDS})
    if live:
        save(seal,done)
    assert read(seal)==done
    print(op,now(),b,sha(seal),flush=True)
if __name__=="__main__":
    assert len(sys.argv)==2
    run(sys.argv[1])
