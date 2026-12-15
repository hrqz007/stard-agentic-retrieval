"""Single DeepSeek dispatcher. Job receipts, budget and restart checks precede each dispatch."""
from design import *
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
import fcntl, time, math
FILES=["design.py","batch.py","protocol_v12.md"]

def meta():
    return dict(parent=PARENT,code={s:filehash(P/s) for s in FILES},stages=list(STAGES),
                carry=PREPAID,limit=CEILING,n=N)
def locked():
    spec=read("lock.json")
    assert spec["settings"]==meta()
    return spec

def ledger():
    sent={p.stem for p in api.CACHE.glob("*.sent")}
    raw={p.stem for p in api.CACHE.glob("*.json")}
    assert sent==raw,"unresolved prior request, never resend"
    by=Counter()
    states=Counter()
    for p in api.CACHE.glob("*.json"):
        x=json.loads(p.read_bytes())
        assert math.isfinite(x["charge"]) and x["charge"]>=0 and x["slot"] in STAGES
        by[x["slot"]]+=x["charge"]
        states[x["slot"],x["status"]]+=1
    return PREPAID+sum(by.values()),by,states

def confirm(data,db):
    info=Counter()
    outcomes=Counter()
    result=[]
    for v in data:
        a=dict(i=v["i"])
        for s in ("Q","E"):
            x=load_call(v,s,db)
            act,flag=response(x,s)
            a[s]=act
            a[s+"_status"]=flag
            outcomes[s+"_"+act]+=1
            info[s+"_"+flag]+=1
        result.append(a)
    save("actions.json",dict(when=now(),file=save_rows("routes.jsonl",result),counts=outcomes,states=info,
        n=len(result),disagree=sum(r["Q"]!=r["E"] for r in result)))
    print("decisions sealed",read("actions.json"),flush=True)

def search(data,db):
    assert (P/"actions.json").exists()
    sys.path.insert(0,str(B/"src"))
    import rank
    rank.tok.tmp_dir=str(P)
    rank.DATA=B/"data"
    rank.DEPTH=20
    assert rank.jieba.__version__=="0.42.1"
    flags=Counter()
    queries=[]
    for v in data:
        x=load_call(v,"W",db)
        q,flag=response(x,"W")
        flags[flag]+=1
        queries.append((v["i"],rank.normalize(q),"",{}))
    idx=rank.Corpus(queries)
    results=[]
    for v,(i,q,_,_) in zip(data,queries,strict=True):
        ids=rank.ids(idx.rank(q)) if q else []
        pool=joinpool(v,ids)
        results.append(dict(i=i,terms=q,ids=ids,added=len(pool)-len(v["c"]["50"])))
    save("supplement.json",dict(file=save_rows("search.jsonl",results),at=now(),n=N,
          rank=filehash(B/"src/rank.py"),flags=flags,same=sum(v["added"]==0 for v in results),
          added=sum(v["added"] for v in results)))
    print("supplement sealed",read("supplement.json"),flush=True)

def generate(stage,data,db,first):
    tags=("Q","E") if stage=="route" else (stage,)
    for j,v in enumerate(data):
        if j>=first:
            break
        for s in tags:
            i=v["i"]
            if reuse(v,s):
                continue
            p=outfile(s,i)
            if p.exists():
                load_call(v,s,db)
                continue
            assert not p.with_suffix(".sent").exists()
            b=request(v,s,db)
            assert len(b)<800000
            # Reserve at peak price, charge unknown network outcomes in full.
            hold=(len(b)+4096+4*json.loads(b)["max_tokens"])*2/1e6
            yield s,i,b,hold

def runstage(stage,data,db,token,concurrency,spent,deadline,count=N):
    jobs=generate(stage,data,db,count)
    job=next(jobs,None)
    futures={}
    outcomes=Counter()
    pause=None
    print("stage",stage,now(),count,round(spent,4),flush=True)
    with ThreadPoolExecutor(max_workers=concurrency) as workers:
        while futures or job:
            if time.monotonic()>deadline or (P/"STOP").exists():
                pause="checkpoint"
            while job and not pause and len(futures)<concurrency:
                if spent+sum(futures.values())+job[3]>CEILING-.05:
                    break
                futures[workers.submit(api.send,job,token)]=job[3]
                job=next(jobs,None)
            if not futures:
                pause=pause or "ledger_limit"
                break
            done,_=wait(futures,return_when=FIRST_COMPLETED)
            for fut in done:
                x=fut.result()
                maxcost=futures.pop(fut)
                spent+=x["charge"]
                outcomes[x["status"]]+=1
                n=sum(outcomes.values())
                if x["charge"]>maxcost or x["status"] in {"invalid","http_401","http_402","http_403"}:
                    pause="inspect_api"
                if n-outcomes["ok"]>max(6,.04*n):
                    pause="inspect_rate"
                if n%200==0:
                    print(now(),stage,n,dict(outcomes),round(spent,3),flush=True)
    print(stage,pause or "complete",now(),dict(outcomes),round(spent,4),flush=True)
    if pause:
        sys.exit(3)
    return spent

def run(end,concurrency,seconds):
    assert 1<=concurrency<=96 and 30<=seconds<=3100
    g=(P/"guard").open("a")
    fcntl.flock(g,fcntl.LOCK_EX|fcntl.LOCK_NB)
    verify_sources()
    locked()
    assert not (P/"pred_lock.json").exists()
    assert not (P/"STOP").exists()
    spent=ledger()[0]
    deadline=time.monotonic()+seconds
    items=dataset()
    data=sorted(items,key=lambda v:sha(f"order11:{v['i']}".encode()))
    db=old.corpus()
    token=api.key()
    if not (P/"actions.json").exists():
        spent=runstage("route",data,db,token,min(concurrency,44),spent,deadline)
        confirm(items,db)
    fill(items)
    if end=="route":
        return
    if not (P/"supplement.json").exists():
        spent=runstage("W",data,db,token,min(concurrency,44),spent,deadline)
        search(items,db)
    fill(items)
    if end=="search":
        return
    for s in ("T","D","H"):
        done=f"stage_{s.lower()}.json"
        if not (P/done).exists():
            if s=="H":
                spent=runstage(s,data,db,token,12,spent,deadline,12)
                if end=="pilot":
                    return
            spent=runstage(s,data,db,token,concurrency if s=="H" else min(58,concurrency),spent,deadline)
            stats=Counter()
            for v in items:
                cached=reuse(v,s)
                if cached:
                    stats["reuse_"+cached]+=1
                else:
                    stats[load_call(v,s,db)["status"]]+=1
            save(done,dict(at=now(),states=stats,ledger=round(spent,6)))
        if end==s:
            break
    print("all requested stages finished",now(),ledger()[:2],flush=True)

if __name__=="__main__":
    if sys.argv[1]=="freeze":
        verify_sources()
        assert len(dataset())==N
        oldcharges=sum(json.loads(p.read_bytes())["charge"] for p in (A/"calls").glob("*.json"))
        assert oldcharges<=PREPAID
        save("lock.json",dict(when=now(),settings=meta()))
        api.CACHE.mkdir()
        print("locked",now(),filehash(P/"lock.json"),flush=True)
    elif sys.argv[1]=="run":
        assert sys.argv[2] in ("route","search","pilot","T","D","H")
        run(sys.argv[2],int(sys.argv[3]),int(sys.argv[4]))
