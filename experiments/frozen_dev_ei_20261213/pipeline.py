"""Predict first. No relevance labels are fetched here."""
from calls import *
import fcntl
def split():
    raw=blob("dev.query.txt")
    dev=sorted((int(i),q) for i,q in (line.split("\t",1) for line in raw))
    train={int(i):q for i,q in (s.split("\t",1) for s in (B/"data/train.query.txt").read_text(encoding="utf-8-sig").splitlines())}
    past=old.inputs()
    assert len(set(i for i,q in dev))==len(dev) and train.keys()==past.keys()
    redact=re.compile(r"https?://\S+|[\w.+-]+@[\w.-]+|(?<!\d)\d{7,}[Xx]?|(?:电话|手机号|微信号|QQ号|身份证号|姓名|我名叫|我叫)[：:是为 ]+[\w-]+")
    watch=re.compile(r"我叫|我名叫|身份证号[是为:]|微信号[是为:]|邮箱[是为:]|路\d+号|手机号码[是为:]|联系电话|QQ号[是为:]|家庭住址|[\d -]{8,}")
    cleaned=[redact.sub("某信息",q) for i,q in dev]
    tests=[x for i,q in dev for x in (q,redact.sub("某信息",q))]
    ref=[x for i in train for x in (train[i],past[i]["q"])]
    def linked(texts):
        parent=list(range(len(texts)//2))
        def root(a):
            while a!=parent[a]:
                parent[a]=parent[parent[a]]
                a=parent[a]
            return a
        g=grouped(texts)[0]
        for j,group in enumerate(g):
            a,b=root(j//2),root(group//2)
            parent[max(a,b)]=min(a,b)
        return [root(j) for j in range(len(parent))]
    mixed=linked(ref+tests)[len(train):]
    groups=linked(tests)
    output=[dict(i=i,q=s,group=g,cross=(i in train or m<len(train)),blocked=bool(watch.search(s))) for
        (i,q),s,g,m in zip(dev,cleaned,groups,mixed,strict=True)]
    audit=dict(n=len(dev),groups=len(set(groups)),max_group=max(Counter(groups).values()),
          changed=sum(s!=q for (_,q),s in zip(dev,cleaned)),blocked=sum(v["blocked"] for v in output),
          id_overlap=sum(i in train for i,q in dev),exact=sum(norm(q) in set(map(norm,ref)) for i,q in dev),
          crossed=sum(v["cross"] for v in output),devsha=digest(P/"data/dev.query.txt"))
    print("SPLIT",audit,flush=True)
    save("split.json",audit)
    lines("clean.jsonl",output)
    return output
def retrieve(data,revs,db,bundle):
    queries=[(v["i"],rank.normalize(v["q"]),rank.normalize(r["r"]),{}) for v,r in zip(data,revs,strict=True)]
    index=rank.Corpus(queries)
    result=[]
    for u,r,(i,q,s,_) in zip(data,revs,queries,strict=True):
        assert u["i"]==r["i"]==i
        raw=dict(id=i,q=index.rank(q),r=index.rank(s))
        a,b=rank.ids(raw["q"]),rank.ids(raw["r"])
        f=rank.fusion(a,b,60,100,1.)[0]
        assert f
        v=dict(**u,a=a[:50],b=b[:50],x=dict(F=f,O=a[:10],R=b[:10]),r=r["r"],raw=raw)
        v["candidates"]={k:sorted(set(a[:k]+b[:k]+f),key=lambda d:sha(f"depth:20261213:{i}:{d}".encode())) for k in K}
        feat=signals(v,{tag:raw[tag] or [[None,0.]] for tag in ("q","r")},db)
        k=K[route(feat,bundle)["Full"]]
        pools=six.menus(v,k,raw,r["r"],db)
        t=dict(i=i,k=k,g=u["group"],fold=-1,maps={m:dict(ds=ds) for m,ds in pools.items()})
        z=joint.build(v,t,raw,r["r"],db)
        v["menus"]={m:pools[m] for m in joint.OLDMETHODS}
        v["menus"].update(Shared=z["Shared"],Joint=z["Joint"])
        v["z"]=z
        result.append(v)
    return result
def situations():
    seq=rows("pools.jsonl")
    for v in seq:
        v["candidates"]={int(k):a for k,a in v["candidates"].items()}
    return seq
def finalize(data,replies,db):
    rng=random.Random(SEED)
    plans=[]
    for v,(act,receipts) in zip(data,replies,strict=True):
        m=v["menus"].copy()
        m.update(Agent=act["docs"],Matched=make_matched(v["z"],act,m["Large"],rng),High=m["Joint"])
        for name,ds in m.items():
            assert len(ds)==len(set(ds)) and set(v["x"]["F"])<=set(ds)<=set(m["Large"])
            if name!="Large":
                assert len(ds)==v["z"]["n"]
            if name in ("Agent","Matched","Joint"):
                assert set(v["z"]["locked"])<=set(ds)
        plans.append(dict(i=v["i"],action=act,menus=m,calls=len(receipts)))
    lines("plans.jsonl",plans)
    return plans
def run(which):
    assert not (P/"data/qrels.dev.tsv").exists()
    bundle=verify()
    if which=="prepare":
        data=split()
        print("before requests",now(),flush=True)
        token=ag.key()
        revs=batch("rewrite",data,lambda v:rewrite(v,token))
        lines("revisions.jsonl",revs)
        print("rewrite",Counter(v["status"] for v in revs),flush=True)
        db=old.corpus()
        data=retrieve(data,revs,db,bundle)
        lines("pools.jsonl",data)
        print("DEPTH",Counter(v["z"]["k"] for v in data),"TRIGGER",sum(v["z"]["active"] for v in data))
    elif which=="plan":
        data=situations()
        db=old.corpus()
        token=ag.key()
        replies=batch("agent",[v for v in data],lambda v:action(v,db,token))
        plans=finalize(data,replies,db)
        print(Counter(w["action"]["end"] for w in plans),sum(w["calls"] for w in plans))
    else:
        predict_all(which)
def predict_all(which):
    assert which in ("rank","high","seal")
    data=situations()
    db=old.corpus()
    plans=rows("plans.jsonl")
    pending={}
    preds=[]
    for v,w in zip(data,plans,strict=True):
        assert v["i"]==w["i"]
        result={}
        for m,ds in w["menus"].items():
            if which!="seal" and (m=="High")!=(which=="high"):
                continue
            if v["blocked"]:
                result[m]=dict(ds=v["x"]["F"],state="blocked",rel=None)
                continue
            body,rel=spec(v,m,ds,db)
            if which=="seal":
                rec=call(v["i"],body,rel,None)
                out,flag=parse(rec,ds,v["x"]["F"])
                assert len(out)==len(set(out))==min(10,len(ds)) and set(out)<=set(ds)
                result[m]=dict(ds=out,state=flag,rel=rel)
            else:
                pending[rel]=(v["i"],body,rel)
        preds.append(dict(i=v["i"],results=result))
    if which!="seal":
        token=ag.key()
        todo=[entry for entry in pending.values() if not (P/entry[-1]).exists()]
        results=batch(which,todo,lambda x:call(*x,token),20 if which=="high" else 16)
        print("STATUS",len(pending),Counter(r["status"] for r in results))
        return
    lines("predictions.jsonl",preds)
    base=["lock.json","data/dev.query.txt","split.json","clean.jsonl","revisions.jsonl","pools.jsonl","plans.jsonl","predictions.jsonl"]
    meta=dict(utc=now(),n=len(data),sha={f:digest(P/f) for f in base},fee=expense(),receipts={})
    for d in ["rewrites","agent_calls","rerank_calls","high_calls"]:
        names=sorted((P/d).glob("*.json"))
        assert len(names)==len(list((P/d).glob("*.sent")))
        meta["receipts"][d]=[len(names),sha(pack({p.name:digest(p) for p in names}))]
    save("predicted.json",meta)
    print("SEALED PREDICTIONS",digest(P/"predicted.json"),meta["receipts"],meta["fee"],now())
if __name__=="__main__":
    with (P/"run.lock").open("a") as fp:
        fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run(sys.argv[1])
