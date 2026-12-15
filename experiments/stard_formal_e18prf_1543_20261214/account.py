"""Audit every transport attempt against a consumed receipt before any scoring."""
from formal import *
from collections import Counter,defaultdict
from decimal import Decimal
LOCK="cdcc1a75384aee59b2294baf01a4ee9692f17fd54e56233a553991429d21018b"
def audit():
    assert sha(ROOT/"lock.json")==LOCK and config()==load(ROOT/"lock.json")["spec"]
    end=load(ROOT/"complete.json")
    assert end["lock"]==LOCK
    hist=defaultdict(list)
    charges=defaultdict(Decimal)
    uncertain=Decimal("0")
    states=Counter()
    arm=Counter()
    signal=0
    unsignaled=Counter()
    unsignaled_ids=defaultdict(set)
    retry_ids=set()
    retry_counts=Counter()
    digest=hashlib.sha256()
    times=[]
    for x in receipts():
        slot,attempt=x["slot"].rsplit("-",1)
        p=API/(x["slot"]+"_"+str(x["i"])+".json")
        digest.update(pack([p.name,sha(p)]))
        charge=Decimal(str(x["charge"]))
        assert charge>=0 and allowed(datetime.datetime.fromisoformat(x["utc"]))
        times.append(x["utc"])
        key=(x["i"],slot)
        hist[key].append((int(attempt),x))
        states[x["status"]]+=1
        if "finish" in x:
            assert x["model"]=="deepseek-flash" and x["status"] in ("ok","ended_length")
            signal+=int(bool(x.get("reasoning_signal")))
            if not x.get("reasoning_signal"):
                unsignaled[slot.rsplit("_",1)[0]]+=1
                unsignaled_ids[slot[0]].add(x["i"])
            arm[slot[0]]+=1
            charges[slot[0]]+=charge
        else:
            uncertain+=charge
    assert arm==end["ledger"]["calls"] and states==end["ledger"]["states"]
    usable=Counter()
    clean=Counter()
    failures=Counter()
    short=Counter()
    shared=Counter()
    for i in range(N):
        path=RUN/"calls"/str(i)
        row=load(RUN/"records"/f"{i}.json")
        assert row["qid"]==i
        for a in "PRF":
            usable[a+"_"+row[a]["status"]]+=1
            for stage,rounds,attempts,fixes in row[a]["trace"]["calls"]:
                sent=0
                for turn in range(1,rounds+1):
                    slot=f"{a}_{stage}_{turn}"
                    req=load(path/(slot+".json"))
                    history=sorted(hist.pop((i,slot)))
                    assert 1<=len(history)<=4 and len(history)==req["attempts"]
                    assert (path/(slot+".sent")).read_text()==req["payload"]
                    for k,(attempt,x) in enumerate(history,1):
                        assert k==attempt and x["payload"]==req["payload"]
                        assert ("finish" in x)==(k==len(history))
                    last=history[-1][1]
                    assert all(req[k]==last[k] for k in ("status","payload","model","reasoning_signal"))
                    assert req["raw"]==(last.get("raw") or "")
                    retry_counts[len(history)]+=1
                    if len(history)>1:
                        retry_ids.add(i)
                        failures[a]+=len(history)-1
                    if last["status"]=="ended_length":
                        short[a]+=1
                    sent+=len(history)
                assert sent==attempts
                if rounds==2:
                    clean[a]+=1
        p=path/"P_rank_1.json"
        r=path/"R_rank_1.json"
        if p.exists() and r.exists() and load(p)["payload"]==load(r)["payload"]:
            shared["identical_input"]+=1
            x,y=row["P"]["ranking"],row["R"]["ranking"]
            if x!=y:
                shared["order_different"]+=1
            if set(x[:5])!=set(y[:5]):
                shared["top5_different"]+=1
    assert not hist and usable==end["counts"] and sum(usable.values())==3*N
    assert sum(failures.values())==len(times)-sum(arm.values())
    paid=sum(charges.values())
    assert abs(float(paid+uncertain)-end["ledger"]["spent_bound"])<1e-7
    assert paid+uncertain<=Decimal("218.27")
    return dict(start=min(times),last_request=max(times),calls=arm,states=states,outputs=usable,
                recovered_transmissions=failures,structural_retries=clean,truncated=short,
                reasoning_signals=signal,no_signal=unsignaled,no_signal_qids={k:sorted(v) for k,v in unsignaled_ids.items()},
                retried_questions=len(retry_ids),transmission_histogram={str(k):v for k,v in retry_counts.items()},
                identical_PR=shared,digest=digest.hexdigest(),
                billed_cny={a:str(charges[a]) for a in "PRF"},receipt_total=str(paid),
                unknown_upper=str(uncertain),total_with_holds=str(Decimal("101.73")+paid+uncertain))
if __name__=="__main__":
    x=audit()
    commit(ROOT/"audit.json",x)
    print(x)
