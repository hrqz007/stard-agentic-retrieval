"""Evaluation only. No model calls. Use only sealed whole-arm results."""
from prepare import *
from math import log2,fsum
from paired import paired

def loaded(slot):
    p=P/f"pred_{slot}.jsonl"
    seal=read(f"seal_{slot}.json")
    assert seal["design"]==digest(P/"design.json") and seal["slot"]==slot
    assert seal["predictions"]==digest(p) and seal["n"]==N
    assert all(digest(P/f)==h for f,h in seal["code"].items())
    x={r["i"]:r for r in records(p)}
    assert set(x)==set(range(N))
    return x

def score(ids,g,k):
    p=[j for j,d in enumerate(ids[:k],1) if d in g]
    den=fsum(1/log2(j+1) for j in range(1,min(len(g),k)+1))
    return [len(p),len(p)/len(g),fsum(1/log2(j+1) for j in p)/den,1/p[0] if p else 0]

def metric(rows,labels):
    assert len(rows)==len(labels)
    n=len(rows)
    h,r,d,t=zip(*rows)
    return dict(n=n,hit=sum(x>0 for x in h),full=sum(x==m for x,m in zip(h,labels)),links=sum(h),
                recall=fsum(r)/n,ndcg=fsum(d)/n,mrr=fsum(t)/n)

def bound(counts,sizes,k):
    return dict(upper=fsum(min(x,k)/m for x,m in zip(counts,sizes))/N,
                hit=sum(x>0 for x in counts),full=sum(x==m<=k for x,m in zip(counts,sizes)))

def diagnose(counts,sizes,rows,k):
    status=Counter()
    gaps=[[],[],[]]
    for a,m,(h,*_) in zip(counts,sizes,rows,strict=True):
        assert 0<=h<=min(k,a)<=m
        why="found" if h==m else "size" if m>k else "missing" if a<m else "order"
        status[why]+=1
        if h==0:
            status["empty_pool" if not a else "empty_order"]+=1
        v=[m-a,max(0,a-k),min(a,k)-h]
        assert sum(v)==m-h and min(v)>=0
        for out,x in zip(gaps,v):
            out.append(x)
    return dict(questions=status,links=[sum(g) for g in gaps],
          deficits=[fsum(v/m for v,m in zip(g,sizes))/N for g in gaps])

def gold():
    p=rr.G/"release/dataset.jsonl"
    assert digest(p)=="af6f89cc2cfe4d855aac857ebd4aff3d64fd50f2d26deabd4042c6fb12759ff1"
    rows=list(records(p))
    assert len(rows)==N
    x={r["qid"]:r for r in rows}
    assert x.keys()==set(range(N))
    g=[set(x[i]["doc_ids"]) for i in range(N)]
    assert all(g) and sum(map(len,g))==2717
    return g,[x[i]["question"] for i in range(N)]

def delta(a,b,g,q,k):
    dif=[]
    c=Counter()
    for u,v,s in zip(a,b,g,strict=True):
        new,old=set(u[:k])&s,set(v[:k])&s
        t=len(new)-len(old)
        c["win" if t>0 else "loss" if t<0 else "tie"]+=1
        c["plus"]+=len(new-old)
        c["minus"]+=len(old-new)
        c["rescue"]+=int(bool(new) and not old)
        c["lost"]+=int(bool(old) and not new)
        c["now_full"]+=int(new==s and old!=s)
        c["not_full"]+=int(new!=s and old==s)
        dif.append(t/len(s))
    return dict(pairs=c,interval=paired(q,dif))

def run(slot):
    lock()
    pred=loaded(slot)
    base=slot=="base"
    pairs={"B2_20":["F"],"B2_50":["F","B2_20"],"B3_50":["B2_50","F"]}
    other={k:loaded("base" if k=="F" else k) for k in pairs.get(slot,[])}
    pools={r["i"]:r for r in records(P/"pools.jsonl")}
    assert pools.keys()==set(range(N))
    g,q=gold()
    m=list(map(len,g))
    counts={str(d):[len(set(pools[i]["c"][str(d)])&s) for i,s in enumerate(g)] for d in DEPTHS}
    result=dict(slot=slot,n=N,seal=digest(P/f"seal_{slot}.json"),scores={},comparisons={})
    if base:
        result["ceiling"]={d:{k:bound(c,m,k) for k in CUTS} for d,c in counts.items()}
    methods=list(pred[0]["s"])
    detail=[]
    for name in methods:
        ids=[pred[i]["s"][name] for i in range(N)]
        assert all(len(seq)==len(set(seq))<=10 for seq in ids)
        scores={k:[score(seq,s,k) for seq,s in zip(ids,g,strict=True)] for k in CUTS}
        table={k:metric(arr,m) for k,arr in scores.items()}
        rec=dict(table=table)
        if name==slot or name=="F":
            subset={}
            for kind in ("single","multi"):
                idx=[i for i,j in enumerate(m) if (j==1)==(kind=="single")]
                subset[kind]=metric([scores[5][i] for i in idx],[m[i] for i in idx])
            rec["sub"]=subset
            rec["extra"]={f"{x}_{y}":sum(a[0]<b[0] for a,b in zip(scores[x],scores[y])) for x,y in ((1,3),(3,5),(5,10))}
            d="50" if name=="F" else slot.split("_")[1]
            rec["against_pool"]=d
            rec["diagnosis"]={k:diagnose(counts[d],m,scores[k],k) for k in (5,10)}
            for i,seq in enumerate(ids):
                detail.append([i,[scores[k][i][0] for k in CUTS],[j for j,did in enumerate(seq,1) if did in g[i]],
                          pred[i].get("state","base"),[did for did in seq if did in g[i]]])
            for label,pr in other.items():
                before=[pr[i]["s"][label] for i in range(N)]
                result["comparisons"][label]={k:delta(ids,before,g,q,k) for k in (5,10)}
        result["scores"][name]=rec
    assert len(detail)==N
    with (P/f"detail_{slot}.json.gz").open("xb") as f:
        f.write(gzip.compress(pack(detail),mtime=0))
    result["detail"]=digest(P/f"detail_{slot}.json.gz")
    result["stamp"]=now()
    save(f"scores_{slot.lower()}.json",result)
    print(slot,result["stamp"],{s:[t["table"][5]["hit"],t["table"][5]["full"],round(t["table"][5]["recall"],6)] for s,t in result["scores"].items()},flush=True)

if __name__=="__main__":
    for slot in sys.argv[1:]:
        run(slot)
