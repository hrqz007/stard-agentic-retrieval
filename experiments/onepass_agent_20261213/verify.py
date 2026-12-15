"""Independent offline audit from original BM25 ids, raw aliases and group ids."""
from pathlib import Path
from collections import defaultdict,Counter
import math
import json
import hashlib
from statistics import mean

root=Path(__file__).resolve().parent
base=root.parent
old=base/"depth_agent_20261213"
K=[10,20,30,50]
def obj(p):
    return json.loads(p.read_bytes())

def lines(p):
    return list(map(json.loads,p.open()))

def reconstruct(src,i,g):
    a,b=src[i]
    left,right=({d:r for r,d in enumerate(side[:100],1)} for side in (a,b))
    def order(d):
        return -sum(1/(60+x[d]) for x in (left,right) if d in x),d
    f=sorted(set(left)|set(right),key=order)[:10]
    result=[]
    for k in K:
        s=set(a[:k])|set(b[:k])|set(f)
        ids=sorted(s,key=lambda t:hashlib.sha256(("depth:20261213:%d:%d"%(i,t)).encode()).digest())
        rec=obj(old/"receipts"/f"k{k}_{i}.json")
        t=json.loads(rec["raw"])["top"]
        assert len(t)==len(set(t))==min(len(s),10)
        good=[ids[j-101] for j in t if 101<=j<=100+len(s)]
        hard=f if len(good)<len(t) else good.copy()
        for d in f:
            if len(good)<10 and d not in good:
                good.append(d)
        assert len(good)==len(set(good))==len(t)
        hits=g&set(good)
        dcg=sum(1/math.log2(2+good.index(h)) for h in hits)
        idcg=sum(1/math.log2(2+j) for j in range(min(10,len(g))))
        u=rec["usage"]
        result.append(dict(hit=hits,docs=good,pool=s,ndcg=dcg/idcg,original=len(g&set(hard))/len(g),
                           tokens=u["prompt_tokens"]+u["completion_tokens"]))
    return result

def audit():
    gold=defaultdict(set)
    for row in (base/"data/qrels.train.tsv").read_text().splitlines():
        i,_,d,label=map(int,row.split())
        assert label==1
        gold[i].add(d)
    src={}
    for part in ("pilot100","rest1135"):
        for r in lines(base/"runs"/part/"initial.jsonl"):
            src[r["id"]]=[[d for d,v in r[h]] for h in ["q","r"]]
    summary=obj(root/"summary.json")
    params=obj(root/"controller.json")
    routes=lines(root/"decisions.jsonl")
    feats=lines(root/"features.jsonl")
    paired=lines(root/"outcomes.jsonl")
    randoms=(root/"controls.bin").read_bytes()
    original={r["i"]:K.index(r["agent"]) for r in lines(old/"routes.jsonl")}
    n=len(routes)
    assert n==len(src)==len(gold)==len(set(r["i"] for r in routes))==1235
    assert len(randoms)==500*n
    split=defaultdict(set)
    tracker=defaultdict(Counter)
    diag=defaultdict(Counter)
    fees=[]
    for pos,(r,x,y) in enumerate(zip(routes,feats,paired,strict=True)):
        i=r["i"]
        assert i==x["i"]==y["i"]
        split[x["group"]].add(x["fold"])
        inputs=x["pure"]+x["shared"]+x["context"]
        for fit in params[str(x["fold"])].values():
            m=fit["model"]
            z=[max(-4,min(4,(v-a)/s))-c for v,(a,s,c) in zip(inputs,m["norm"])]
            loss=[a+sum(v*b for v,b in zip(z,bs)) for a,bs in zip(m["intercept"],m["beta"])]
            for name,price in fit["prices"].items():
                values=[l+price*b*w*.001 for l,b,w in zip(loss,x["sizes"],fit["coef"])]
                assert values[r[name]]<=min(values)+1e-11
        g=gold[i]
        actions=reconstruct(src,i,g)
        fees.append([u["tokens"] for u in actions])
        for a,c in zip(actions,y["actions"],strict=True):
            assert a["docs"]==c["docs"] and a["tokens"]==c["tokens"]
        fixed=actions[3]["hit"]
        for name in summary:
            if name.startswith("Fixed"):
                j=K.index(int(name[5:]))
            elif name=="Random":
                j=randoms[pos]
            elif name=="OldSteps":
                j=original[i]
            else:
                j=r[name]
            act=actions[j]
            h=act["hit"]
            t=tracker[name]
            t["hits"]+=len(h)
            t["tokens"]+=act["tokens"] if name!="OldSteps" else sum(fees[-1][:j+1])
            t["complete"]+=h==g
            t["first"]+=act["docs"][0] in g
            t["recall"]+=len(h)/len(g)
            t["ndcg"]+=act["ndcg"]
            t["original"]+=act["original"]
            t["lost"]+=len(fixed-h)
            t["gain"]+=len(h-fixed)
            t["drop_zero"]+=int(bool(fixed) and not h)
            if name in ("Full","Budget88","CostOnly","Random","Fixed30"):
                z=diag[name]
                missing=fixed-h
                has=act["pool"]
                z["missing_outside"]+=len(missing-has)
                z["missing_inside"]+=len(missing&has)
                z["outside_macro"]+=len(missing-has)/len(g)/n
                z["inside_macro"]+=len(missing&has)/len(g)/n
                z["gain_macro"]+=len(h-fixed)/len(g)/n
                z["empty_pool_zero"]+=int(bool(fixed) and not h and not g&has)
                z["some_in_pool_zero"]+=int(bool(fixed) and not h and bool(g&has))
                z["empty_pool"]+=not g&has
                z["pool_ceiling"]+=min(len(g&has),10)/len(g)/n
                if name=="Full":
                    a,b=src[i]
                    for d in missing-has:
                        z["q_only"]+=int(d in a[:50] and d not in b[:50])
                        z["r_only"]+=int(d in b[:50] and d not in a[:50])
                        z["both"]+=int(d in a[:50] and d in b[:50])
    assert len(split)==1230 and all(len(v)==1 for v in split.values())
    for name,vals in tracker.items():
        for key,v in vals.items():
            if key in ("recall","ndcg","original"):
                v/=n
            assert abs(summary[name][key]-v)<1e-8,(name,key,v)
    for name,z in diag.items():
        assert z["missing_inside"]+z["missing_outside"]==summary[name]["lost"]
        assert z["empty_pool_zero"]+z["some_in_pool_zero"]==summary[name]["drop_zero"]
        assert abs(z["gain_macro"]-z["outside_macro"]-z["inside_macro"]-summary[name]["delta"])<1e-7
    counts=Counter(r["Full"] for r in routes)
    gap=[]
    for off in range(0,len(randoms),n):
        path=randoms[off:off+n]
        assert Counter(path)==counts
        cost=sum(v[k] for v,k in zip(fees,path,strict=True))
        gap.append(abs(cost-summary["Full"]["tokens"]))
    assert max(gap)==obj(root/"matched.json")["max_gap"]
    report=dict(n=n,groups=len(split),rankings=4*n,policies=len(tracker),matching=len(gap),
                max_gap=max(gap),diagnostics=diag)
    print("verified",n,len(split),len(tracker),max(gap),diag["Full"],diag["Budget88"])
    packed=(json.dumps(report,sort_keys=True,separators=(",",":"))+"\n").encode()
    p=root/"audit.json"
    if p.exists():
        assert p.read_bytes()==packed
    else:
        p.write_bytes(packed)

if __name__=="__main__":
    audit()
