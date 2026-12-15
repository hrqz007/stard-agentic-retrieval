"""One Shanghai deployment. All paid dispatches pass through the same locked ledger."""
import collections, concurrent.futures as cf, datetime, fcntl, hashlib, json, math, os
from pathlib import Path
import sys, threading, time, traceback
ROOT=Path(__file__).resolve().parent
B=ROOT.parent
IO=B/"stard_paper_io_v1_20261214"
PIN="13095c60db8b95e6d9c7bb2630519113294744702c33e500e59ee5d3ae9527ed"
SRC=B/"stard_fulljudge_1543_20261214"
RUN=ROOT/"private"
API=ROOT/"billing"
HISTORY=B/"stard_e18af_15_20261214"/"sealed.json"
WORKERS=192
N=1543
CARRY=101.73
LIMIT=218.27
SCALE=10**10
CAP=2182700000000
TZ=datetime.timezone(datetime.timedelta(hours=8))
def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()
assert __debug__ and sha(IO/"FINAL.sha256")==PIN
def verify_files():
    for s in (IO/"FINAL.sha256").read_text().splitlines():
        h,n=s.split(maxsplit=1)
        assert sha(IO/n)==h
verify_files()
sys.path.insert(0,str(IO))
import vault
from schema import pack,load
from vault import commit
pins=vault.sources()
assert sha(HISTORY)==pins[str(HISTORY.relative_to(B))]
assert math.ceil(100*load(HISTORY)["bill"]["total"])/100==CARRY
assert CAP/SCALE+CARRY==320.
af=vault.algorithms()
sys.path.insert(0,str(SRC))
import api15
from api15 import f
assert f.old.API=="https://api.deepseek.com/chat/completions"
f.J=API

def now():
    return datetime.datetime.now(TZ)

def allowed(t):
    minute=t.hour*60+t.minute
    return t.weekday()>=5 or minute<535 or 720<=minute<835 or minute>=1080

def reserve(body):
    z=json.loads(body)
    assert z["max_tokens"] in (12288,16384) and z["model"]=="deepseek-flash"
    assert z["reasoning_effort"]=="high" and z["thinking"]=={"type":"enabled"}
    assert "temperature" not in z and not z.get("tools")
    return (len(body)+4096+4*z["max_tokens"])*20000

def receipts():
    paths=sorted(API.glob("*.json"))
    assert {p.stem for p in paths}=={p.stem for p in API.glob("*.sent")} and not list(API.glob("*.tmp"))
    for path in paths:
        z=load(path)
        assert path.stem==z["slot"]+"_"+str(z["i"]) and 0<=z["i"]<N
        yield z

def update(name,obj):
    tmp=ROOT/(name+".tmp")
    tmp.write_bytes(pack(obj))
    tmp.replace(ROOT/name)

class Gate:
    def __init__(self):
        self.used=self.held=self.active=0
        self.ok=collections.Counter()
        self.states=collections.Counter()
        self.cond=threading.Condition()
        self.abort=False
        for z in receipts():
            self.add(z)
        self.key=None
        assert self.used<=CAP

    def add(self,z):
        charge=round(z["charge"]*SCALE)
        assert charge>=0
        self.used+=charge
        self.states[z["status"]]+=1
        if "finish" in z:
            self.ok[z["slot"].split("_")[0]]+=1

    def info(self):
        with self.cond:
            return dict(at=now().isoformat(),spent_bound=round(self.used/SCALE,8),
                        total_bound=round(CARRY+self.used/SCALE,8),held=round(self.held/SCALE,5),
                        inflight=self.active,calls=dict(self.ok),states=dict(self.states))
    def enter(self,hold):
        with self.cond:
            while True:
                if self.abort or (ROOT/"STOP").exists():
                    raise RuntimeError("paused")
                if not allowed(now()):
                    self.cond.wait(15)
                    continue
                if self.used+hold>CAP:
                    raise RuntimeError("cap")
                if self.used+self.held+hold<=CAP:
                    self.held+=hold
                    self.active+=1
                    return
                self.cond.wait(2)

    def __call__(self,i,slot,body):
        hold=reserve(body)
        for k in range(1,5):
            label=slot+"-"+str(k)
            file=API/f"{label}_{i}.json"
            if file.exists():
                z=load(file)
            else:
                if k>1:
                    time.sleep(2**(k-1))
                self.enter(hold)
                try:
                    z=api15.post((label,i,body,hold/SCALE),self.key)
                except BaseException:
                    with self.cond:
                        self.abort=True
                        self.cond.notify_all()
                    raise
                with self.cond:
                    self.held-=hold
                    self.active-=1
                    self.add(z)
                    if self.used+self.held>CAP or round(z["charge"]*SCALE)>hold:
                        self.abort=True
                        raise RuntimeError("reservation")
                    self.cond.notify_all()
            if f.transport(z) or z["status"] in ("http_500","http_502","http_503","http_504","ConnectionResetError"):
                continue
            f.verifyrec(z,label,i,body)
            return dict(z,attempts=k,raw=z.get("raw") or "")
        raise RuntimeError("unresolved network")

def config():
    return dict(files={n:sha(ROOT/n) for n in ["formal.py","protocol.md"]},io=PIN,algorithm=vault.FROZEN,
        questions=N,model="deepseek-flash",effort="high",arms=["P","R","F"],prior=CARRY,cap=320,limit=LIMIT,
        paid="offpeak",time_zone="UTC+8",receipt=sha(SRC/"api15.py"),workers=WORKERS)

def prepare():
    assert not (ROOT/"lock.json").exists() and not RUN.exists()
    assert allowed(now()) and 0.5+LIMIT<f.checkcash()
    API.mkdir()
    assert all((allowed(datetime.datetime(2026,12,14,h,m,tzinfo=TZ))==a)
               for h,m,a in [(8,55,False),(12,0,True),(13,55,False),(14,0,False),(18,0,True)])
    study=vault.Study(RUN,new=True)
    assert len(study.seed)==N and len(study.q)==N and len(study.db.articles)==55348
    gate=Gate()
    assert not gate.used
    gate.used=CAP
    try:
        gate.enter(1)
    except RuntimeError as ex:
        assert str(ex)=="cap"
    else:
        raise RuntimeError("unlocked")
    commit(ROOT/"lock.json",dict(spec=config(),at=now().isoformat(),before=f.checkcash()))
    for n in ("formal.py","protocol.md"):
        (ROOT/n).chmod(0o400)
    print("locked",now(),sha(ROOT/"lock.json"),len(study.q))

def run():
    spec=load(ROOT/"lock.json")
    assert spec["spec"]==config() and not (RUN/"seal.json").exists()
    study=vault.Study(RUN)
    af.base.terms("合同")
    done={int(p.stem) for p in (RUN/"records").glob("*.json")}
    assert done<=set(range(N))
    gate=Gate()
    assert f.checkcash()>LIMIT-gate.used/SCALE+.1
    gate.key=f.api.key()
    bad={}
    counts=collections.Counter()
    for i in done:
        r=load(RUN/"records"/f"{i}.json")
        counts.update(a+"_"+r[a]["status"] for a in "PRF")
    def snapshot(status):
        update("progress.json",dict(**gate.info(),done=len(done),state=status,errors=bad,
                                    outcomes=dict(counts),pid=os.getpid()))
    snapshot("starting")
    def one(i):
        row=study.collect(i,gate)
        return [arm+"_"+row[arm]["status"] for arm in "PRF"]
    pending=iter(i for i in range(N) if i not in done)
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures={}
        while True:
            while len(futures)<WORKERS and not gate.abort:
                if len(done)<3 and len(futures)+len(done)>=3:
                    break
                j=next(pending,None)
                if j is None:
                    break
                futures[pool.submit(one,j)]=j
                if len(futures)>3 and len(done)<12:
                    time.sleep(.025)
            snapshot("draining" if gate.abort else ("running" if allowed(now()) else "waiting_offpeak"))
            if not futures:
                break
            finished,_=cf.wait(futures,timeout=3,return_when=cf.FIRST_COMPLETED)
            for future in finished:
                i=futures.pop(future)
                try:
                    counts.update(future.result())
                    done.add(i)
                except Exception as exc:
                    line=traceback.extract_tb(exc.__traceback__)[-1]
                    bad[str(i)]=[type(exc).__name__,Path(line.filename).name,line.lineno]
                    if len(bad)<=4:
                        traceback.print_exc()
                    if len(done)<3 or len(bad)>5 or gate.abort or isinstance(exc,(AssertionError,RuntimeError)):
                        with gate.cond:
                            gate.abort=True
                            gate.cond.notify_all()
    assert gate.active==0 and gate.held==0
    snapshot("complete" if len(done)==N else "paused")
    print(now(),len(done),dict(counts),gate.info(),flush=True)
    assert len(done)==N and not bad
    commit(ROOT/"complete.json",dict(lock=sha(ROOT/"lock.json"),counts=dict(counts),ledger=gate.info()))

def main():
    with (ROOT/"guard").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_NB|fcntl.LOCK_EX)
        if sys.argv[1:]==["prepare"]:
            prepare()
        elif sys.argv[1:]==["run"]:
            run()
        else:
            raise ValueError("expect prepare or run")

if __name__=="__main__":
    main()
