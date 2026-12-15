"""Five-issue pilot. No entry point for full paid batches."""
from dialog16 import *
from threading import Lock
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import fcntl,time,math

PRE=B/"stard_fulljudge_1543_20261214"
assert hashfile(PRE/"FINAL.sha256")=="3e885d81a1665344fd526b52a840e669e1fef0260b1e7cb9ce92d461375241fd"
hist={n:h for h,n in (s.split() for s in (PRE/"FINAL.sha256").read_text().splitlines())}
for item in ("api15.py","run.py","settlement.json"):
    assert hashfile(PRE/item)==hist[item]
sys.path.insert(0,str(PRE))
import api15
from api15 import f
J=P/"calls"
J.mkdir(exist_ok=True)
f.J=J
CARRY=math.ceil(read(PRE/"settlement.json")["conservative"]*100)/100
CAP=3.0
IDS=sample()
assert IDS==[586,515,950,745,416] and CARRY==91.30 and CARRY+CAP<200
assert CFG["model"]==f.old.MODEL=="deepseek-flash" and CFG["thinking"]=={"type":"enabled"}
assert CFG["reasoning_effort"]=="high" and "temperature" not in CFG and CFG["stream"] is False
def scope():
    return dict(sample=IDS,algorithm="SHA256(E16-pilot-20261214:qid) first five",cap=CAP,carry=CARRY,
      src={n:hashfile(P/n) for n in ("policy.json","dialog16.py","library16.py","index.json","pilot16.py","checks16.py","plan.md")},
      invoice=hist["settlement.json"],client=hist["api15.py"],adapter=hist["run.py"],prior=hashfile(PRE/"FINAL.sha256"))
def ledger():
    files=sorted(J.glob("*.json"))
    assert {x.stem for x in files}=={x.stem for x in J.glob("*.sent")} and not list(J.glob("*.tmp"))
    amount=reserve=0.
    states=Counter()
    for p in files:
        x=read(p)
        assert x["i"] in IDS and p.stem==x["slot"]+"_"+str(x["i"])
        states[x["status"]]+=1
        if "finish" in x:
            amount+=x["charge"]
        else:
            reserve+=x["charge"]
    assert amount+reserve<CAP
    return dict(n=len(files),states=states,spent=amount,reserve=reserve,total=CARRY+amount+reserve,
        digest=digest(pack({a.name:hashfile(a) for a in files})))
class ChargeGate:
    def __init__(self,live):
        self.live=live
        self.lock=Lock()
        before=ledger()
        self.used=before["spent"]+before["reserve"]
        self.hold=0.
        if live:
            assert f.checkcash()>CAP+0.5
            self.token=f.api.key()
    def issue(self,i,step,body):
        assert i in IDS and 1<=step<=LIMIT+2
        assert len(body)<=350000
        hold=api15.reserve(body)
        for attempt in range(1,5):
            slot=f"turn{step}-{attempt}"
            p=J/(slot+"_"+str(i)+".json")
            if p.exists():
                data=read(p)
            else:
                assert self.live and not p.with_suffix(".sent").exists()
                if attempt>1:
                    time.sleep(2)
                with self.lock:
                    if self.used+self.hold+hold>=CAP-.02:
                        raise RuntimeError("pilot budget guard")
                    self.hold+=hold
                data=api15.post((slot,i,body,hold),self.token)
                with self.lock:
                    self.hold-=hold
                    self.used+=data["charge"]
                    assert 0<=data["charge"]<=hold and self.used+self.hold<CAP
            f.verifyrec(data,slot,i,body)
            if not f.transport(data):
                return data
        raise RuntimeError("network replay limit")
def play(i,q,db,gate):
    s=Session(q,db)
    errors=[]
    calls=[]
    for turn in range(1,LIMIT+3):
        b=s.request()
        rec=gate.issue(i,turn,b)
        calls.append(dict(slot=rec["slot"],payload=rec["payload"],thinking=rec["reasoning_signal"]))
        if rec["status"]!="ok":
            s.fallback(rec["status"])
            break
        try:
            s.act(parse(rec["raw"]))
        except Invalid as error:
            errors.append(dict(turn=turn,error=str(error)))
            if len(errors)>1 or turn==LIMIT+2:
                s.fallback("invalid")
                break
            s.error=str(error)
        if s.result is not None:
            break
    result=dict(qid=i,question=digest(q.encode()),calls=calls,errors=errors,**s.snapshot())
    filename=P/f"trace_{i}.json"
    if gate.live and not filename.exists():
        save(filename,result)
    assert result==read(filename)
    print(now(),i,s.status,[x["tool"] for x in s.history],"calls",len(calls),"docs",len(s.ids),"ranked",len(s.result),flush=True)
    return result
def main(op):
    guard=(P/"guard").open("a")
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    assert op in ("pin","pilot","verify")
    db=Library()
    questions=inputs()
    if op=="pin":
        from checks16 import check_all
        check_all(db)
        assert ledger()["n"]==0
        cash=f.checkcash()
        assert cash>CAP+.5
        save(P/"pilot_lock.json",dict(at=now(),scope=scope(),before=cash,
           input_digests={str(i):digest(questions[i].encode()) for i in IDS}))
        for name in scope()["src"]:
            (P/name).chmod(0o400)
        print(now(),"approved pilot scope",IDS,"fee ceiling",CAP,flush=True)
        return
    pre=read(P/"pilot_lock.json")
    assert pre["scope"]==scope() and all(digest(questions[i].encode())==pre["input_digests"][str(i)] for i in IDS)
    live=op=="pilot"
    assert not live or not (P/"predictions.json").exists()
    gate=ChargeGate(live)
    with ThreadPoolExecutor(max_workers=5) as executor:
        results=list(executor.map(lambda i:play(i,questions[i],db,gate),IDS))
    bill=ledger()
    assert abs(bill["total"]-CARRY-gate.used)<1e-8 and abs(gate.hold)<1e-7
    assert sum(len(v["calls"]) for v in results)==sum(n for s,n in bill["states"].items() if s in ("ok","ended_length"))
    if live:
        save(P/"predictions.json",dict(at=now(),lock=hashfile(P/"pilot_lock.json"),ledger=bill,
          outcomes={str(i):hashfile(P/f"trace_{i}.json") for i in IDS}))
    a=read(P/"predictions.json")
    assert a["lock"]==hashfile(P/"pilot_lock.json") and a["ledger"]==bill
    assert a["outcomes"]=={str(i):hashfile(P/f"trace_{i}.json") for i in IDS}
    print(now(),op,bill,flush=True)
if __name__=="__main__":
    assert len(sys.argv)==2
    main(sys.argv[1])
