"""Network-only amendment. Restore interrupted tasks from their exact request signatures."""
from seal import *
import copy
from concurrent.futures import ThreadPoolExecutor
R=P/"recovery"
LIMIT=97.
TREE="a2dfb098ef6fabb685a1f28b1804ce08b46136373cc9bb51c08e37a6579c85c7"
def network(x):
    return x["status"] in {"http_408","http_500","http_502","http_503","http_504","http_520","http_521",
        "http_522","http_523","http_524","RemoteDisconnected","URLError","TimeoutError","ConnectionResetError",
        "ConnectionAbortedError","IncompleteRead","SSLEOFError","BrokenPipeError","ConnectionError"}

def payload(v,s,db):
    if s=="R":
        cfg=json.loads((B/"runs/pilot100/cloud/config.json").read_bytes())
        assert cfg["url"]==old.API and cfg["settings"]["model"]==old.MODEL
        return json.dumps(dict(**cfg["settings"],messages=[dict(role="system",content=cfg["system"]),
                         dict(role="user",content=v["q"])])).encode()
    if s in "MK":
        return prior.body(v,20 if s=="M" else 50,"B2",db)
    return request(v,s,db)

def source(s,i):
    if s=="R":
        return prior.rr.V/f"rewrites/q{i}.json"
    if s in "MK":
        k=20 if s=="M" else 50
        f=A/"calls"/f"B2_{k}_{i}.json"
        return f if f.exists() else depth.path(k,i)
    return P/"calls"/f"{s}_{i}.json"

def badkeys():
    bad=set()
    for f in (P/"calls").glob("*.json"):
        x=json.loads(f.read_bytes())
        if network(x):
            bad.add((x["i"],x["slot"]))
    for tag in ("M","K"):
        for i in range(N):
            x=json.loads(source(tag,i).read_bytes())
            if network(x):
                bad.add((i,tag))
    items,status=prior.rr.inputs()
    assert status=={"ok":1542,"fallback":1}
    assert network(json.loads(source("R",725).read_bytes()))
    bad.add((725,"R"))
    return bad

def bootstrap(checkpoint=True):
    pins()
    assert filehash(P/"network_amendment.md")==TREE
    if checkpoint:
        assert read("network_lock.json")["code"]=={f:filehash(P/f) for f in ("recover.py","rebuild.py","network_amendment.md")}
    if (P/"pred_lock.json").exists():
        lockdoc=read("pred_lock.json")
        assert lockdoc["frozen"]==filehash(P/"predictions.jsonl") and lockdoc["receipts"]==raw_sha()

def billing():
    files=list(R.glob("*.json"))
    assert {p.stem for p in files}=={p.stem for p in R.glob("*.sent")},"uncertain request - do not resubmit"
    docs=[json.loads(p.read_bytes()) for p in files]
    return sum(x["charge"] for x in docs)

def step(token,tasklist,workers=4):
    before=read("accounting.json")["ledger"]
    assert api.CACHE==P/"calls"
    api.CACHE=R
    try:
        todo=list(tasklist)
        assert len(set((i,tag) for i,tag,b in todo))==len(todo)
        for attempt in range(1,4):
            new=[]
            for i,tag,b in todo:
                f=api.outpath(tag+str(attempt),i)
                if f.is_file():
                    x=json.loads(f.read_bytes())
                    assert x["payload"]==sha(b)
                    continue
                assert not f.with_suffix(".sent").exists()
                hold=(len(b)+4096+4*json.loads(b)["max_tokens"])*2/1e6
                new.append((tag+str(attempt),i,b,hold))
            for k in range(0,len(new),workers):
                group=new[k:k+workers]
                assert before+billing()+sum(v[3] for v in group)<LIMIT-.05,"budget"
                assert not (P/"STOP").exists()
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    res=list(pool.map(lambda v:api.send(v,token),group))
                for task,x in zip(group,res):
                    assert x["charge"]<=task[3]
                    if x["status"]!="ok" and not network(x):
                        raise ValueError((task[:2],x["status"]))
            left=[]
            for i,tag,b in todo:
                x=json.loads(api.outpath(tag+str(attempt),i).read_bytes())
                assert x["payload"]==sha(b) and x["i"]==i and x["slot"]==tag+str(attempt)
                if network(x):
                    left.append((i,tag,b))
                else:
                    assert x["status"]=="ok" and x["finish"]=="stop" and x["model"]==old.MODEL
            if todo:
                print("pass",now(),attempt,"issued",len(new),"unresolved",len(left),"ledger",round(before+billing(),4),flush=True)
            if not left:
                return
            todo=left
            time.sleep(4*attempt)
        raise RuntimeError("network still unavailable")
    finally:
        api.CACHE=P/"calls"

def resolved(i,tag,b):
    for n in (1,2,3):
        f=R/f"{tag}{n}_{i}.json"
        x=json.loads(f.read_bytes())
        assert f.with_suffix(".sent").exists() and x["payload"]==sha(b) and x["slot"]==tag+str(n) and x["i"]==i
        if network(x):
            continue
        assert x["status"]=="ok" and x["model"]==old.MODEL and x["finish"]=="stop"
        return x
    raise ValueError((i,tag))

def redo(bad,vs,db,token):
    todo=[]
    for i,s in sorted(bad):
        x=json.loads(source(s,i).read_bytes())
        b=payload(vs[i],s,db)
        assert network(x) and x["payload"]==sha(b) and x["i"]==i
        todo.append((i,s,b))
    print("interrupted",len(set(i for i,s in bad)),len(bad),Counter(s for i,s in bad),flush=True)
    step(token,todo)
    return {(i,s):resolved(i,s,b) for i,s,b in todo}

def rebuild_pool(data,repairs):
    # BM25 index needs only the terms of the new queries; IDF still covers every article.
    sys.path.insert(0,str(B/"src"))
    import rank
    rank.tok.tmp_dir=str(P)
    rank.DATA=B/"data"
    rank.DEPTH=200
    new={}
    for (i,s),x in repairs.items():
        if s=="R":
            q=x["raw"].strip()
            assert 3<=len(q)<=250 and "\n" not in q and re.search("[一-鿿]",q)
            new[i,s]=rank.normalize(q)
        if s=="W":
            q,state=response(x,s)
            new[i,s]=rank.normalize(q)
    queries=[(i,rank.normalize(data[i]["q"]),q,{}) for (i,s),q in new.items()]
    index=rank.Corpus(queries)
    supplement={r["i"]:r["ids"] for r in records(P/"search.jsonl")}
    updates=[]
    for (i,s),q in new.items():
        v=data[i]
        ids=rank.ids(index.rank(q))
        if s=="R":
            a=rank.ids(index.rank(rank.normalize(v["q"])))
            assert a[:10]==v["s"]["O"]
            f=rank.fusion(a,ids,60,100)[0]
            v["s"].update(R=ids[:10],F=f)
            for k in (20,50,100,200):
                v["c"][str(k)]=sorted(set(a[:k]+ids[:k]+f),key=lambda d:sha(f"depth:20261213:{i}:{d}".encode()))
                v["s"][f"F{k}"]=prior.fusion(a,ids,k)
            # Deeper diagnostic rankings are not recomputed or used in this comparison.
            v["s"].pop("F500",None)
            v["c"].pop("500",None)
        else:
            ids=ids[:20]
            supplement[i]=ids
        updates.append(dict(i=i,stage=s,q=q,ids=ids))
    for i,s in new:
        data[i]["extra"]=joinpool(data[i],supplement[i])
    return updates
