"""Offline scoring after candidate and response hashes have been fixed."""
import sys
from collections import defaultdict,Counter
from math import log2,ceil
import csv
import io
from statistics import mean
from design import P,V,B,D,old,pack,seal,digest,checked,sha,json,K,METHODS,dataset,payload,prior
from depth import cost
sys.path.insert(0,str(V))
checked(V/"replay.py","3c728ba2109d082d94b5654df2065dd7356aa3c4189dc88594eddf1188faf889")
from replay import decode
RECEIVED="5c1fedb38d04e20813f1ae05bbeaade8537fafbed25abaca672f58702a960e12"

def verify_sources():
    receipt=json.loads(checked(P/"received.json",RECEIVED))
    assert digest(P/"dispatch.py")==receipt["dispatch"]
    cfg=json.loads(checked(P/"plan.json",receipt["plan"]))
    for name,h in cfg["files"].items():
        assert digest(P/name)==h
    jobs=list(map(json.loads,(P/"jobs.jsonl").open()))
    assert len(list((P/"receipts").glob("*.sent")))==len(list((P/"receipts").glob("*.json")))==len(jobs)==receipt["n"]
    raw=[(P/"receipts"/(j["hash"]+".json")).read_bytes() for j in jobs]
    assert sha(b"".join(raw))==receipt["receipts"]
    return {j["hash"]:json.loads(r) for j,r in zip(jobs,raw,strict=True)}

def totals(receipts):
    p,c,h,fee=map(sum,zip(*(cost(r) for r in receipts)))
    return dict(n=len(receipts),inputs=p,outputs=c,cached=h,tokens=p+c,estimated=round(fee,7),
                status=dict(Counter(r["status"] for r in receipts)),model=dict(Counter(r.get("model","") for r in receipts)))

def cases():
    new=verify_sources()
    labels=defaultdict(set)
    data=checked(B/"data/qrels.train.tsv","f8fe6531287326d06ef541a0e02f16fd59ccf324ce736537aeb9b5208c8a9fc9")
    for line in data.splitlines():
        q,_,d,l=map(int,line.split())
        assert l==1 and d not in labels[q]
        labels[q].add(d)
    assert len(labels)==1235 and sum(len(g) for g in labels.values())==2205
    paths=list(map(json.loads,(P/"menus.jsonl").open()))
    db=old.corpus()
    samples=dataset()
    assert len(paths)==len(samples)==1235 and set(labels)=={v["i"] for v in samples}
    used=set()
    results=[]
    for v,t in zip(samples,paths,strict=True):
        i=t["i"]
        assert i==v["i"]
        f=v["x"]["F"]
        g=labels[i]
        z=dict(i=i,k=t["k"],fold=t["fold"],group=t["g"],labels=g,
               left=set(v["a"]),right=set(v["b"]),items={})
        for m in METHODS:
            r=t["maps"][m]
            menu=r["ds"]
            key=r["h"]
            if r["k"] is None:
                reply=new[key]
                used.add(key)
            else:
                reply=json.loads(prior(r["k"],i).read_bytes())
            assert reply["i"]==i and reply["payload"]==key==sha(payload(i,v["q"],menu,db))
            assert f==[d for d in f if d in menu]
            ok=reply["status"]=="ok"
            source=reply.get("raw","") if ok else ""
            docs=decode(source,menu,f)
            assert len(docs)==min(len(menu),10)==len(set(docs)) and set(docs)<=set(menu)
            try:
                ids=json.loads(source)["top"]
                valid=(isinstance(ids,list) and len(set(ids))==len(ids)==min(10,len(menu)) and
                       all(type(j)==int and 101<=j<=100+len(menu) for j in ids))
            except (ValueError,KeyError,TypeError):
                valid=False
            hits=g.intersection(docs)
            pool=g.intersection(menu)
            p,c,h,fee=cost(reply)
            idcg=sum(1/log2(2+j) for j in range(min(len(g),10)))
            dcg=sum(1/log2(2+j) for j,d in enumerate(docs) if d in g)
            z["items"][m]=dict(menu=set(menu),pool=pool,hits=hits,chosen=docs,
                    recall=len(hits)/len(g),ndcg=dcg/idcg,ceiling=min(len(pool),10)/len(g),
                    exact=int(hits==g),some=int(bool(hits)),first=int(docs[0] in g),empty=int(not pool),
                    invalid=int(not valid),fallback=int(not ok),tokens=p+c,inputs=p,outputs=c,cached=h,
                    fee=fee,ms=reply["ms"],strict=len(g.intersection(docs if valid else f))/len(g))
        results.append(z)
    assert used==set(new)
    return results,totals(new.values())

def summary(cases,m):
    vals=[z["items"][m] for z in cases]
    s=dict(n=len(vals))
    for name in ("recall","ndcg","ceiling","ms","strict"):
        s[name]=round(mean(v[name] for v in vals),9)
    for name in ("exact","some","first","empty","tokens","inputs","outputs","cached","invalid","fallback"):
        s[name]=sum(v[name] for v in vals)
    for name in ("menu","hits","pool"):
        s[name]=sum(len(v[name]) for v in vals)
    s["fee"]=round(sum(v["fee"] for v in vals),7)
    s["p95ms"]=sorted(v["ms"] for v in vals)[ceil(.95*len(vals))-1]
    s["drop_zero"]=sum(bool(z["items"]["Large"]["hits"]) and not bool(r["hits"]) for z,r in zip(cases,vals))
    s["outside"]=sum(len(z["items"]["Large"]["hits"]-r["pool"]) for z,r in zip(cases,vals))
    s["inside"]=sum(len(z["items"]["Large"]["hits"]&r["pool"]-r["hits"]) for z,r in zip(cases,vals))
    return s

def delta(cases,m,ref):
    z=Counter()
    for row in cases:
        a=row["items"][m]
        b=row["items"][ref]
        large=row["items"]["Large"]
        z["changed"]+=int(a["menu"]!=b["menu"])
        z["swaps"]+=len(a["menu"]-b["menu"])
        z["won"]+=int(a["recall"]>b["recall"])
        z["lost"]+=int(a["recall"]<b["recall"])
        z["same"]+=int(a["recall"]==b["recall"])
        z["rescue"]+=int(bool(a["hits"]) and not b["hits"])
        z["zero"]+=int(bool(b["hits"]) and not a["hits"])
        z["rescue50"]+=int(bool(large["hits"]) and bool(a["hits"]) and not b["hits"])
        z["zero50"]+=int(bool(large["hits"]) and bool(b["hits"]) and not a["hits"])
        for tag in ("pool","hits"):
            for what,ds in [("plus",a[tag]-b[tag]),("minus",b[tag]-a[tag])]:
                z[tag+"_"+what]+=len(ds)
                for d in ds:
                    group="both" if d in row["left"] and d in row["right"] else (
                        "original" if d in row["left"] else "rewrite" if d in row["right"] else "f")
                    z[tag+"_"+what+"_"+group]+=1
        z["new_from_new"]+=len(a["hits"]-b["pool"])
        z["lost_by_pool"]+=len(b["hits"]-a["pool"])
        z["new_from_same"]+=len((a["hits"]-b["hits"])&b["pool"])
        z["lost_by_rank"]+=len((b["hits"]-a["hits"])&a["pool"])
    assert z["new_from_new"]+z["new_from_same"]==z["hits_plus"]
    assert z["lost_by_rank"]+z["lost_by_pool"]==z["hits_minus"]
    return dict(z)

def main():
    rows,paid=cases()
    full={m:summary(rows,m) for m in METHODS}
    five=json.loads(checked(V/"summary.json","40a02aa50fa729dd66fdadd06e0d09906cea15ff3ffb4f7230f762b8394fb8bf"))
    for m,ref in [("Base","Full"),("Large","Fixed50")]:
        for k in ("recall","ndcg","hits","tokens","first","drop_zero"):
            assert full[m][k]==five[ref][k],(m,k,full[m][k],five[ref][k])
    summary_groups={}
    for g in ("shallow","single","multi","k10","k20","k30","f0","f1","f2","f3","f4"):
        subset=[z for z in rows if g in ("shallow" if z["k"]!=50 else "large",
                   "single" if len(z["labels"])==1 else "multi","k"+str(z["k"]),"f"+str(z["fold"]))]
        summary_groups[g]=dict(n=len(subset),scores={m:round(mean(v["items"][m]["recall"] for v in subset),9)
                                    for m in ("Dual","Base","Quota","Text","RRF","Large")})
    diffs={m:delta(rows,"Dual",m) for m in METHODS if m!="Dual"}
    diffs["RRF_Base"]=delta(rows,"RRF","Base")
    qlog=io.StringIO()
    w=csv.writer(qlog,lineterminator="\n")
    w.writerow(["qid","fold","group","depth","nlabels","nmenu",
              *[f"{m}_{tag}" for m in METHODS for tag in ("in_pool","hits","tokens","invalid")]])
    for z in rows:
        values=[z["items"][m] for m in METHODS]
        w.writerow([z["i"],z["fold"],z["group"],z["k"],len(z["labels"]),len(values[0]["menu"]),
                    *[s for t in values for s in (len(t["pool"]),len(t["hits"]),t["tokens"],t["invalid"])]])
    seal(P/"per_query.csv",qlog.getvalue().encode())
    seal(P/"metrics.json",pack(full))
    seal(P/"changes.json",pack(diffs))
    seal(P/"slices.json",pack(summary_groups))
    seal(P/"usage.json",pack(paid))
    for name,a in full.items():
        print(name,*(a[k] for k in ("ceiling","recall","ndcg","hits","drop_zero","tokens","invalid")))
    print("main",diffs["Base"])
    print("billed",paid)
if __name__=="__main__":
    main()
