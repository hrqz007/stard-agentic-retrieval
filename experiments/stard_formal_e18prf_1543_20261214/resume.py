"""Transport-only amendment: throttle interrupted connections; do not change model inputs."""
from formal import *
from collections import Counter
import re

LOCK="cdcc1a75384aee59b2294baf01a4ee9692f17fd54e56233a553991429d21018b"

def reconcile(batch):
    assert sha(ROOT/"lock.json")==LOCK and load(ROOT/"lock.json")["spec"]==config()
    assert not (RUN/"seal.json").exists() and not (ROOT/"complete.json").exists()
    state=load(ROOT/"progress.json")
    assert state["state"]=="paused" and not state["inflight"] and not state["held"]
    assert all(v==["RuntimeError","formal.py",100] for v in state["errors"].values())
    bill=list(receipts())
    pending={}
    for marker in sorted((RUN/"calls").glob("*/*.sent")):
        if marker.with_suffix(".json").exists():
            continue
        i=int(marker.parent.name)
        assert str(i) in state["errors"] and not (RUN/"records"/f"{i}.json").exists()
        digest=marker.read_text()
        assert re.fullmatch("[0-9a-f]{64}",digest)
        prior=[z for z in bill if z["i"]==i and z["slot"].split("-")[0]==marker.stem]
        assert len(prior)<4
        for k,z in enumerate(prior,1):
            assert z["payload"]==digest and "finish" not in z and f.transport(z)
            assert z["slot"]==marker.stem+"-"+str(k)
        pending[marker]=len(prior)
    assert len(pending)==len(state["errors"]) and len(set(p.parent for p in pending))==len(pending)
    dst=ROOT/batch
    dst.mkdir(exist_ok=False)
    commit(dst/"reconcile.json",dict(original=LOCK,time=now().isoformat(),worker_change=[192,64],
        receipts=len(bill),held=math.fsum(z["charge"] for z in bill if "finish" not in z),
        missing={str(p.relative_to(RUN)):k for p,k in pending.items()},code=sha(Path(__file__))))
    for p in pending:
        p.rename(dst/(p.parent.name+"_"+p.name))
    (ROOT/"progress.json").rename(dst/"progress.json")
    (ROOT/"STOP").rename(dst/"STOP")
    print("reconciled",len(pending),Counter(pending.values()),flush=True)

def execute():
    study=vault.Study(RUN)
    af.base.terms("合同")
    gate=Gate()
    assert f.checkcash()>LIMIT-gate.used/SCALE+0.1
    gate.key=f.api.key()
    done={int(p.stem) for p in (RUN/"records").glob("*.json")}
    counts=Counter()
    for i in done:
        item=load(RUN/"records"/f"{i}.json")
        counts.update(a+"_"+item[a]["status"] for a in "PRF")
    trouble={}
    target=64
    def snapshot(status):
        update("progress.json",dict(**gate.info(),done=len(done),state=status,errors=trouble,
                                     outcomes=dict(counts),pid=os.getpid(),target=target))
    def submit(i):
        row=study.collect(i,gate)
        return [arm+"_"+row[arm]["status"] for arm in "PRF"]
    snapshot("starting")
    pending=iter(i for i in range(N) if i not in done)
    with cf.ThreadPoolExecutor(max_workers=96) as pool:
        queue={}
        last=gate.info()["states"]
        while True:
            current=gate.info()["states"]
            n=sum(current.values())-sum(last.values())
            if n>=300:
                errors=n-sum(current.get(k,0)-last.get(k,0) for k in ("ok","ended_length"))
                target=max(24,target-16) if errors>=3 else min(88,target+4) if errors==0 else target
                last=current
            while len(queue)<target and not gate.abort:
                i=next(pending,None)
                if i is None:
                    break
                queue[pool.submit(submit,i)]=i
            snapshot("draining" if gate.abort else ("running" if allowed(now()) else "waiting_offpeak"))
            if not queue:
                break
            finished,_=cf.wait(queue,timeout=3,return_when=cf.FIRST_COMPLETED)
            for future in finished:
                i=queue.pop(future)
                try:
                    counts.update(future.result())
                    done.add(i)
                except Exception as exc:
                    line=traceback.extract_tb(exc.__traceback__)[-1]
                    trouble[str(i)]=[type(exc).__name__,Path(line.filename).name,line.lineno]
                    if len(trouble)<=3:
                        traceback.print_exc()
                    if len(trouble)>6 or gate.abort or isinstance(exc,(AssertionError,RuntimeError)):
                        with gate.cond:
                            gate.abort=True
                            gate.cond.notify_all()
    assert gate.active==0 and gate.held==0
    snapshot("complete" if len(done)==N else "paused")
    print(now(),len(done),dict(counts),gate.info(),flush=True)
    assert len(done)==N and not trouble
    commit(ROOT/"complete.json",dict(lock=LOCK,counts=dict(counts),ledger=gate.info()))

if __name__=="__main__":
    with (ROOT/"guard").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_NB|fcntl.LOCK_EX)
        assert sha(ROOT/"lock.json")==LOCK and load(ROOT/"lock.json")["spec"]==config()
        if sys.argv[1:]==["resume"]:
            reconcile("throttle1")
            execute()
        elif sys.argv[1:]==["continue"]:
            assert not (ROOT/"complete.json").exists() and not (ROOT/"STOP").exists()
            execute()
        else:
            raise ValueError("resume or continue")
