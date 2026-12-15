"""Submit only uncached post-decision menus. Distinct, atomic request receipts."""
from joint import P,checked,json,pack,dataset,old,digest,seal,payload,sha
from agent import key,exchange_api,fcntl,ThreadPoolExecutor,sys,Counter,cost

LOCK="cdc5f4e6550f6a49864562b3bffbbc69b081f6a983a509facc2f6e0c1ffe52c5"

def main():
    guard=(P/"rerank_calls"/".lock").open("a")
    fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
    cfg=json.loads(checked(P/"frozen.json",LOCK))
    for name,h in cfg["files"].items():
        assert digest(P/name)==h
    seal(P/"rerank.sha256",(digest(P/"rerank.py")+"\n").encode())
    jobs=list(map(json.loads,(P/"jobs.jsonl").open()))
    assert len(jobs)==cfg["jobs"]
    cases={v["i"]:v for v in dataset()}
    db=old.corpus()
    token=key()
    start,stop=map(int,sys.argv[1:])
    assert 0<=start<stop<=len(jobs)
    where=P/"rerank_calls"
    assert {p.stem for p in where.glob("*.json")}=={j["hash"] for j in jobs[:start]}
    assert len(list(where.glob("*.sent")))==start
    paid=cfg["decision_cny"]+sum(cost(json.loads(p.read_bytes()))[3] for p in where.glob("*.json"))
    def one(job):
        i,h=job["i"],job["hash"]
        body=payload(i,cases[i]["q"],job["ds"],db)
        assert sha(body)==h
        return exchange_api(body,where/(h+".json"),i,token,"rank")
    stats=Counter()
    with ThreadPoolExecutor(max_workers=16) as pool:
        for j in range(start,stop,48):
            if paid>=11.2:
                raise RuntimeError("budget guard")
            rs=list(pool.map(one,jobs[j:min(j+48,stop)]))
            for r in rs:
                paid+=cost(r)[3]
                stats[r["status"]]+=1
            print(j+len(rs),dict(stats),round(paid,5),flush=True)
            if sum(r["status"]!="ok" for r in rs)>2:
                raise RuntimeError("check responses")
    if stop==len(jobs):
        raw=sha(b"".join((where/(j["hash"]+".json")).read_bytes() for j in jobs))
        info=dict(n=stop,hash=raw,freeze=LOCK,code=digest(P/"rerank.py"),total_cny=round(paid,7))
        seal(P/"received.json",pack(info))
        print(info,digest(P/"received.json"))

if __name__=="__main__":
    main()
