"""E17. Matched fifteen-case rerun only; immutable request receipts, no label I/O."""
from paired import *
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from collections import Counter
import time,math,fcntl

CLIENT=B/"stard_fulljudge_1543_20261214"
assert sha(CLIENT/"FINAL.sha256")=="3e885d81a1665344fd526b52a840e669e1fef0260b1e7cb9ce92d461375241fd"
client_pin={n:h for h,n in (z.split() for z in (CLIENT/"FINAL.sha256").read_text().splitlines())}
for file in ("api15.py","run.py"):
    assert sha(CLIENT/file)==client_pin[file]
sys.path.insert(0,str(CLIENT))
import api15
from api15 import f

DIR=ROOT/"calls"
DIR.mkdir(exist_ok=True)
f.J=DIR
UPPER=10.
CARRY=math.ceil(100*read(PREV/"sealed.json")["bill"]["total"])/100
assert CARRY==92.39 and CARRY+UPPER<200

def protocol(cases):
    return dict(ids=IDS,arms=list(ARMS),max_fee=UPPER,carry=CARRY,previous=LAST["sealed.json"],
        src={n:sha(ROOT/n) for n in ("paired.py","prompts.json","tests.py","trial17.py","protocol.md")},
        client=client_pin["api15.py"],index=PINS["index.json"],prefix=RANK["prefix.jsonl"],
        inputs={str(i):digest(pack(cases[i])) for i in IDS})

def reserve(body):
    o=json.loads(body)
    assert o["model"]==f.old.MODEL=="deepseek-flash" and o["thinking"]=={"type":"enabled"}
    assert o["reasoning_effort"]=="high" and o["max_tokens"] in (12288,16384) and "temperature" not in o
    return (len(body)+4096+4*o["max_tokens"])*2/1e6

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
    def send(self,i,arm,stage,turn,body):
        assert i in IDS and turn in (1,2) and len(body)<400000
        assert stage in SLOTS and (arm=='P' if stage=='plan' else arm in ARMS)
        charge=reserve(body)
        for attempt in range(1,5):
            slot=f"{arm}_{stage}_{turn}-{attempt}"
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

def bind(gate,i,arm,log):
    def ask(stage,data,validate):
        error=""
        for turn in (1,2):
            body=request(stage,data,error)
            x=gate.send(i,arm,stage,turn,body)
            z=dict(slot=x["slot"],payload=x["payload"],stage=stage,fix=[],error="")
            log.append(z)
            if x["status"]!="ok":
                error=x["status"]
            else:
                try:
                    obj,z["fix"]=normalize_action(x["raw"])
                    return validate(obj)
                except Invalid as e:
                    error=str(e)
            z["error"]=error
        raise End(stage+":"+error)
    return ask

def archive(gate,arm,i,v):
    path=ROOT/f"{arm}_{i}.json"
    if gate.live and not path.exists():
        save(path,v)
    assert read(path)==v
    return v

def planner(i,cases,gate):
    q=cases[i][0]
    log=[]
    ask=bind(gate,i,"P",log)
    try:
        plan=ask("plan",dict(question=q),lambda o:valid_plan(o,q))
    except End:
        plan=None
    return archive(gate,"P",i,dict(i=i,plan=plan,log=log))

def execute(key,cases,db,gate,plans):
    arm,i=key
    q,rewrite=cases[i]
    plan=plans[i]["plan"]
    log=[]
    if plan is not None:
        pool=Pool(db,q,plan,arm,rewrite)
        ret=pool.result(bind(gate,i,arm,log))
    else:
        ret=dict(status="plan_invalid",ranking=[],initial=0,initial_rrf=[],mapping=[],checks=None,rechecked=None,extra=[])
    out=archive(gate,arm,i,dict(i=i,arm=arm,plan=sha(ROOT/f"P_{i}.json"),log=log,**ret))
    print(now(),arm,i,ret["status"],ret["initial"],len(ret["extra"]),len(ret["mapping"]),len(log),flush=True)
    return out

def run(op):
    assert op in ("lock","pilot","verify")
    guard=(ROOT/"guard").open("a")
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    db=SafeLibrary()
    cases=sources(db)
    cfg=protocol(cases)
    lock=ROOT/"lock.json"
    seal=ROOT/"sealed.json"
    if op=="lock":
        from tests import test
        test(db)
        assert bill()["count"]==0 and not seal.exists()
        cash=f.checkcash()
        assert cash>UPPER+.5
        save(lock,dict(at=now(),config=cfg,before=cash))
        for n in cfg["src"]:
            (ROOT/n).chmod(0o400)
        print(now(),IDS,"limit",UPPER,sha(lock))
        return
    live=op=="pilot"
    assert (not seal.exists()) if live else seal.exists()
    assert read(lock)["config"]==cfg
    if not live:
        def disabled(*args):
            raise RuntimeError("offline")
        api15.post=disabled
    gate=Gate(live)
    keys=[(arm,i) for j,i in enumerate(IDS) for arm in (ARMS if j%2==0 else ARMS[::-1])]
    with ThreadPoolExecutor(max_workers=5) as pool:
        plans={r["i"]:r for r in pool.map(lambda i:planner(i,cases,gate),IDS)}
        print(now(),"plans",sum(bool(x["plan"]) for x in plans.values()),"of",len(plans),flush=True)
        items=list(pool.map(lambda key:execute(key,cases,db,gate,plans),keys))
    b=bill()
    assert abs(gate.hold)<1e-8 and abs(gate.used+CARRY-b["total"])<1e-8
    assert sum(len(t["log"]) for t in list(plans.values())+items)==sum(b["states"][n] for n in ["ok","ended_length"])
    done=dict(lock=sha(lock),bill=b,outcomes={f"{a}_{i}.json":sha(ROOT/f"{a}_{i}.json") for a in ("P",*ARMS) for i in IDS})
    if live:
        save(seal,done)
    assert read(seal)==done and len(done["outcomes"])==45
    print(op,now(),b,sha(seal),flush=True)
if __name__=="__main__":
    assert len(sys.argv)==2
    run(sys.argv[1])
