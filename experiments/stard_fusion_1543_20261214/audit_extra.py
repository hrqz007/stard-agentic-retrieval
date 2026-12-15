"""Independent accounting against another copy of STARD labels; no inference calls."""
from fuse import *
import gzip,math
def same(x,y):
    assert abs(x-y)<1e-10,(x,y)

def accounting():
    p=read(P/"judge_lock.json")
    done=read(P/"judge_done.json")
    assert done["lock"]==sha(P/"judge_lock.json") and done["pred"]==sha(P/"actions.jsonl")
    assert all(sha(P/k)==h for k,h in p["plan"]["scope"].items())
    assert sha(P/"protected.jsonl")==read(P/"protect_done.json")["pred"]
    assert sha(P/"lists.jsonl")==read(P/"list_lock.json")["pred"]
    journal=P/"calls"
    files=sorted(journal.glob("*.json"))
    assert {v.stem for v in files}=={v.stem for v in journal.glob("*.sent")}
    assert not list(journal.glob("*.tmp"))
    assert hashlib.sha256(pack({k.name:sha(k) for k in files})).hexdigest()==done["calls"]
    retries=[]
    log=defaultdict(list)
    spent=held=0.
    for path in files:
        r=read(path)
        assert path.stem==r["slot"]+"_"+str(r["i"])
        log[r["i"]].append(r)
        if "finish" in r:
            spent+=r["charge"]
        else:
            held+=r["charge"]
    for i,arr in log.items():
        assert [x["slot"] for x in arr]==["J-"+str(n) for n in range(1,len(arr)+1)]
        assert len(set(x["payload"] for x in arr))==1
        assert all("finish" not in x for x in arr[:-1])
        assert arr[-1]["status"] in ("ok","ended_length") and arr[-1]["model"]=="deepseek-flash"
        if len(arr)>1:
            retries.append([i,[x["status"] for x in arr]])
    assert len(log)==1521
    sig=hashlib.sha256(pack([[i,log[i][0]["payload"]] for i in sorted(log)])).hexdigest()
    assert sig==p["plan"]["inputs"]
    z=done["ledger"]
    same(z["total"],p["plan"]["carry"]+spent+held)
    assert len(files)==z["count"] and z["total"]<p["plan"]["upper"]<200 and spent+held<10
    return log,dict(count=len(files),unique=len(log),network=retries,unresolved=0,spent=spent,
        reserve=held,carry=p["plan"]["carry"],bound=z["total"],limits=[10,200])
def verify():
    log,bill=accounting()
    F=P.parent/"stard_failure_1543_20261214"
    f=manifest(F,"e4c88d61b65d2c539af966be9f43265805bcc31765247bf3ff85dd6fd931d6fe","BASELINE.sha256")
    assert f["cases.jsonl"]==sha(F/"cases.jsonl")
    case={e["qid"]:set(e["doc_ids"]) for e in rows(F/"cases.jsonl")}
    assert len(case)==1543 and sum(map(len,case.values()))==2717
    pre=rows(P/"lists.jsonl")
    acts=rows(P/"actions.jsonl")
    protected=rows(P/"protected.jsonl")
    actual={s:read(P/(s+"_effects.json")) for s in "HA"}
    scores=defaultdict(Counter)
    effects=defaultdict(Counter)
    counts=Counter()
    facets=Counter()
    trace=[]
    opp=defaultdict(Counter)
    assert len(pre)==len(acts)==len(protected)==N
    for i,(p,r,h) in enumerate(zip(pre,acts,protected,strict=True)):
        assert i==p["i"]==r["i"]==h["i"]
        y=case[i]
        a=p["ids"]
        j=r["choice"]
        why=r["reason"]
        counts[why]+=1
        orig=a["T"]
        d=a["D"]
        opts=[v for v in d if v not in orig]
        assert (i in log)==bool(opts)==(why!="no_choice")
        assert (why=="swap")==bool(j)
        if j:
            raw=json.loads(log[i][-1]["raw"])
            assert raw["action"]=="SWAP" and raw["choice"]==j and 1<=j<=len(opts)
            assert r["cite"]=={k:raw[k] for k in ("anchor","quote","facet")}
            facets[raw["facet"]]+=1
        expected=orig[:9]+[opts[j-1]] if j else orig
        assert r["ids"]==expected and len(set(expected))==10
        altered=any(p["strict"][k]!=a[k] for k in "TD")
        assert r["strict"]==(p["strict"]["T"] if altered else expected)
        for field in ("ids","strict"):
            x=dict(p[field],H=h[field],A=r[field])
            q=list(x["T"][:5])
            for val in x["R"]:
                if val not in q and len(q)<10:
                    q.append(val)
            assert q==x["H"] and x["A"][:9]==x["T"][:9]
            for s,ref in actual.items():
                pos=[j for j,v in enumerate(x[s],1) if v in y]
                for k in (1,3,5,10):
                    w=scores[s,field,str(k)]
                    z=[j for j in pos if j<=k]
                    dcg=lambda ranks:sum(1/math.log2(j+1) for j in ranks)
                    w.update(n=1,hit=int(bool(z)),full=int(len(z)==len(y)),links=len(z),recall=len(z)/len(y),
                             ndcg=dcg(z)/dcg(range(1,min(k,len(y))+1)),mrr=1/z[0] if z else 0)
                    if k<5:
                        continue
                    b=set(x[s][:k])&y
                    for name in ("TRL" if s=="H" else "TRLH"):
                        t=set(x[name][:k])&y
                        delta=len(b)-len(t)
                        o=effects[s,field+"_"+name+str(k)]
                        o["win" if delta>0 else "loss" if delta<0 else "tie"]+=1
                        o.update(delta=delta/len(y),plus=len(b-t),minus=len(t-b),fullup=int(b==y!=t),
                                 fulldown=int(b!=y==t),lost=int(bool(t) and not b),rescue=int(bool(b) and not t))
        av=set(opts)&y
        old=set(orig)&y
        new=set(expected)&y
        s=opp[why]
        s.update(n=1,opportunity=int(bool(av)),added=len(new-old),lost=len(old-new),
            first_available=int(bool(opts) and opts[0] in y),net_up=int(len(new)>len(old)),
            missed_with_pass=int(bool(av) and not j),missed_by_choice=int(bool(av) and j>0 and not new-old),
            different=int(j>1),different_gain=int(j>1 and bool(new-old) and opts[0] not in y),
            different_lost=int(j>1 and opts[0] in y and not new-old))
        trace.append([i,why,j,int(altered),*[ [k for k,doc in enumerate(seq,1) if doc in y] for seq in (h["ids"],expected)],
                      len(new-old),len(old-new),len((set(h["ids"])-set(orig))&y),len((set(orig)-set(h["ids"]))&y)])
    for (s,field,k),w in scores.items():
        metric=actual[s]["metrics"][field][k]
        assert w.keys()==metric.keys()
        for name,val in metric.items():
            same(w[name]/N if name in ("ndcg","recall","mrr") else w[name],val)
    for (s,k),w in effects.items():
        t=actual[s]["tests"][k]
        same(t["delta"],w.pop("delta")/N)
        assert w==Counter(t["pairs"]),(s,k,w,t)
    for s,lock in (("H","protect_done.json"),("A","judge_done.json")):
        assert actual[s]["lock"]==sha(P/lock) and actual[s]["code"]==sha(P/"follow.py")
    assert len(effects)==sum(len(t["tests"]) for t in actual.values())
    dest=P/"additional.json.gz"
    with dest.open("xb") as h:
        h.write(gzip.compress(pack(trace),mtime=0))
    dest.chmod(0o400)
    result=dict(at=now(),source=sha(P/"audit_extra.py"),n=N,cells=len(scores),contrasts=len(effects),
        report={s:sha(P/(s+"_effects.json")) for s in actual},network=bill,actions=counts,
        facets=facets,opportunities=opp,failures=[[a["i"],a["reason"]] for a in acts if a["reason"] not in ("swap","no_choice","keep")],
        size=dest.stat().st_size,export=sha(dest))
    save("audit_extra.json",result)
    print(now(),bill,counts,opp)
if __name__=="__main__":
    verify()
