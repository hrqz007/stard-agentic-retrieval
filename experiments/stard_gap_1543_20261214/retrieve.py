"""One additional query per policy. Blinded, content-addressed candidate and rerank reuse."""
from planning import *
def identities():
    validate()
    a=prior_plans()
    z=read("C_done.json")
    assert z["frozen"]==filehash(P/"decisions.jsonl") and z["calls"]==trail("C")
    return a,rows("decisions.jsonl")
def targets():
    a,r=identities()
    w0={x["i"]:x["terms"] for x in records(V/"search.jsonl")}
    for y in core.read("reretrieval.json")["steps"]:
        if y["stage"]=="W":
            w0[y["i"]]=y["q"]
    for i,(p,d) in enumerate(zip(a,r,strict=True)):
        assert p["i"]==d["i"]==i
        words={"W0":w0[i],**{v["id"]:v["w"] for v in p["items"]}}
        yield dict(i=i,g=w0[i],a=words[d["b"]],b=words[d["t"]],branch=d["branch"])
def sealdb():
    scope=dict(code=filehash(P/"retrieve.py"),p=filehash(P/"P_done.json"),
               c=filehash(P/"C_done.json"),lock=filehash(P/"lock.json"),index=filehash(B/"src/rank.py"))
    return scope
def check():
    assert read("retrieval_lock.json")["scope"]==sealdb()
def collect(live):
    check()
    vs=initial()
    sys.path.insert(0,str(B/"src"))
    import rank
    rank.tok.tmp_dir=str(P)
    rank.DATA=B/"data"
    rank.DEPTH=20
    assert rank.jieba.__version__=="0.42.1"
    assert filehash(B/"src/rank.py")==core.read("supplement.json")["rank"]
    todo=list(targets())
    assert len(todo)==N
    requests=sorted(set(rank.normalize(row[k]) for row in todo for k in ("g","a","b") if row[k]))
    db=rank.Corpus([(i,t,"",{}) for i,t in enumerate(requests)])
    hits={t:rank.ids(db.rank(t)) for t in requests}
    hits[""]=[]
    evidence=Counter()
    rowsout=[]
    for z,v in zip(todo,vs,strict=True):
        i=z["i"]
        assert i==v["i"]
        pools={}
        ts={}
        for s in ("g","a","b"):
            t=rank.normalize(z[s])
            arr=hits[t]
            top=core.joinpool(v,arr)
            ts[s]=sorted({w for w,_,_ in rank.words(t)})
            pools[s]=dict(ids=arr,added=len(top)-len(v["c"]["50"]),sig=sha(pack(top)))
            assert set(v["c"]["50"])<=set(top) and 0<=pools[s]["added"]<=20
            if s=="g":
                assert top==v["extra"],("old supplement",i)
            evidence[s+"_added"]+=pools[s]["added"]
            evidence[s+"_same"]+=not pools[s]["added"]
        dif=[z["a"]!=z["b"],ts["a"]!=ts["b"],pools["a"]["sig"]!=pools["b"]["sig"]]
        assert dif==sorted(dif,reverse=True)
        for k,b in zip(("words","terms","pools"),dif):
            evidence[k]+=b
            evidence[z["branch"]+"_"+k]+=b
        rowsout.append(dict(**z,terms=ts,hit=pools,changes=dif))
    if live:
        h=save("search.jsonl",rowsout,True)
        save("search_lock.json",dict(when=now(),file=h,counts=evidence,stamp=sealdb()))
    else:
        assert rowsout==rows("search.jsonl")
    print("search agrees with E7",now(),len(rowsout),dict(evidence),flush=True)
def archived():
    files={}
    for f in sorted((V/"recovery").glob("*.json")):
        x=receipt(f)
        if x["status"]=="ok":
            slot=x["slot"][:-1]
            k=(x["i"],slot[-1])
            if k not in files or slot.startswith("new"):
                files[k]=f
    return files
def payload(v,pool,db):
    return pack(depth.make(50,dict(i=v["i"],q=v["q"],candidates={50:pool}),db))
def archive_ok(v,alias,pool,db,files):
    i=v["i"]
    f=files.get((i,alias),core.source(alias,i))
    # Identical old pools are checked against their originating receipt.
    if not f.is_file():
        if pool==v["c"]["50"]:
            return archive_ok(v,"K",pool,db,files)
        raise LookupError((i,alias))
    x=receipt(f)
    assert x["payload"]==sha(payload(v,pool,db)) and x["status"]=="ok" and x["model"]==old.MODEL,(i,alias)
    assert prior_decode.parse(x,pool,v["s"]["F"])[0]==v["base"][alias]["ids"]
def ranking(mode,threads):
    check()
    z=read("search_lock.json")
    assert z["file"]==filehash(P/"search.jsonl") and z["stamp"]==sealdb()
    vs=initial()
    db=old.corpus()
    pairs=[]
    need={"A":[], "B":[]}
    count=Counter()
    files=archived()
    for i,(v,q,t) in enumerate(zip(vs,rows("search.jsonl"),targets(),strict=True)):
        assert q["i"]==v["i"]==i and all(q[k]==t[k] for k in t)
        orig=v["c"]["50"]
        same={tuple(orig):"K"}
        if v["extra"]!=orig:
            same[tuple(v["extra"])]= "T"
        if v["c"]["200"] not in [orig,v["extra"]]:
            same[tuple(v["c"]["200"])]= "D"
        assert v["base"]["K"]["ids"]==v["first"]
        x={}
        archive_ok(v,"K",orig,db,files)
        if v["extra"]!=orig:
            archive_ok(v,"T",v["extra"],db,files)
        else:
            assert v["base"]["K"]==v["base"]["T"]
        for tag in ("A","B"):
            p=q["hit"][tag.lower()]
            pool=core.joinpool(v,p["ids"])
            assert sha(pack(pool))==p["sig"]
            alias=same.get(tuple(pool))
            b=payload(v,pool,db)
            if not alias:
                alias=tag
                need[tag].append((i,b))
                same[tuple(pool)]=tag
            elif alias=="D":
                archive_ok(v,"D",pool,db,files)
            count[tag+"_"+alias]+=1
            x[tag]=(alias,pool,b)
        pairs.append(x)
    assert len(pairs)==N
    spec=dict(count=count,inputs=sha(pack([[i,s,a,sha(b)] for i,x in enumerate(pairs) for s,(a,p,b) in x.items()])),
              search=filehash(P/"search_lock.json"),src=sealdb())
    if mode=="prepare":
        save("requests.json",spec)
        print("sealed rerank",now(),count,flush=True)
        return
    assert spec==read("requests.json")
    if mode in need:
        assert not (P/(mode+"_done.json")).is_file()
        runjobs(mode,need[mode],threads)
        save(mode+"_done.json",dict(inputs=spec["inputs"],n=len(need[mode]),ledger=bill(),calls=trail(mode),at=now()))
        return
    assert mode in ("finish","verify")
    for s in need:
        h=read(s+"_done.json")
        assert h["inputs"]==spec["inputs"] and h["calls"]==trail(s)
        runjobs(s,need[s],1,False)
    decisions=rows("decisions.jsonl")
    idsout=[]
    qc=Counter()
    for i,(v,x,d) in enumerate(zip(vs,pairs,decisions,strict=True)):
        ans={k:v["base"][k] for k in "KTDQE"}
        links={}
        for s,(alias,pool,b) in x.items():
            links[s]=[alias,sha(b)]
            f=v["s"]["F"]
            if s==alias:
                u=resolved(s,i,b)
                order,flag,reason=prior_decode.parse(u,pool,f)
                ans[s]=dict(ids=order,strict=order if flag=="ok" else f,flag=flag,why=reason)
            else:
                ans[s]=ans[alias]
            w=ans[s]
            qc[s+"_"+w["flag"]]+=1
            for field in ("ids","strict"):
                a=w[field]
                assert len(a)==len(set(a))<=10 and set(a)<=set(pool)
        ans["S"]=ans["B"] if d["t"]=="W0" else ans["A"]
        if d["t"]=="W0":
            assert ans["B"]==ans["T"]
        if d["b"]=="W0":
            assert ans["A"]==ans["T"]
        if d["b"]==d["t"]:
            assert ans["A"]==ans["B"]
        assert all(u["why"] not in ("RemoteDisconnected","URLError","http_522") for u in ans.values())
        idsout.append(dict(i=i,route=d["branch"],links=links,results=ans))
    if mode=="finish":
        pred=save("predictions.jsonl",idsout,True)
        done=dict(when=now(),code=sealdb(),pred=pred,n=len(idsout),counts=qc,ledger=bill(),cash=checkcash(),
            artifacts={n:filehash(P/n) for n in ("P_done.json","C_done.json","A_done.json","B_done.json",
                      "plans.jsonl","decisions.jsonl","search.jsonl","search_lock.json","requests.json","retrieval_lock.json")})
        save("prediction_lock.json",done)
    else:
        assert idsout==rows("predictions.jsonl")
        assert filehash(P/"predictions.jsonl")==read("prediction_lock.json")["pred"]
    print(now(),mode,qc,"ledger",fee(bill()["total"]),flush=True)

if __name__=="__main__":
    task=sys.argv[1]
    lk=guard()
    if task=="pin":
        identities()
        print("sealed",save("retrieval_lock.json",dict(when=now(),scope=sealdb())))
        Path(__file__).chmod(0o400)
    elif task in ("search","recheck"):
        collect(task=="search")
    else:
        ranking(task,int(sys.argv[2]) if len(sys.argv)>2 else 1)
