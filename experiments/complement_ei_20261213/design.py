"""Deterministic, equal-size menu design. Does not read or train on judgments."""
from pathlib import Path
from collections import Counter, defaultdict
from math import log,fsum,ceil
import hashlib
import json
import re
import sys
import unicodedata

P=Path(__file__).resolve().parent
B=P.parent
D=B/"depth_agent_20261213"
V=B/"onepass_agent_20261213"
sys.path.insert(0,str(D))
from depth import checked,seal,sha,digest,pack,dataset,make,old,K,SOURCES
from depth import path as prior
PLAN="a91aa169807daa38937dfdee5cd9140fcc897bd3ac7841b885b4b9871319337c"
FREEZE4="ba0619564e2fbb3f05dcc8e452645d700006e30b9061fcef996322aad5cf2f94"
FREEZE5="84dbee8069c2dfa06ce197fa42300d576f0c2a43e1dce227d3eb15f153205f78"
METHODS=("Base","RRF","Quota","Text","Dual","Short","Large")
def grams(text):
    s=unicodedata.normalize("NFKC",text).casefold()
    return {w[i:i+2] for w in re.findall(r"[a-z0-9\u3400-\u9fff]+",s) for i in range(len(w)-1)}

def content_order(v,rewrite,bodies,rrf):
    common=set(v["x"]["F"])
    features={d:grams(bodies[d]) for d in rrf}
    def coverage(query):
        terms=sorted(grams(query))
        scores=Counter()
        for d in rrf:
            scores.update(features[d].intersection(terms))
        weights={t:log((len(rrf)+1)/scores[t])/(1+sum(t in features[d] for d in common))
                 for t in terms if scores[t]}
        total=fsum(weights.values()) or 1.
        return {d:fsum(w for t,w in weights.items() if t in features[d])/total for d in rrf}
    raw,rev=coverage(v["q"]),coverage(rewrite)
    rate={d:(raw[d]+rev[d])/2 for d in rrf}
    groups=Counter(rate.values())
    pos=1
    average={}
    for value,count in sorted(groups.items(),reverse=True):
        average[value]=pos+(count-1)*.5
        pos+=count
    ir={d:j for j,d in enumerate(rrf,1)}
    return sorted(rrf,key=lambda d:(ir[d]+average[rate[d]],ir[d]))

def menus(v,chosen,raw,rev,db):
    f=set(v["x"]["F"])
    big=v["candidates"][50]
    full=set(big)
    original=set(v["candidates"][chosen])
    n=len(original)
    if full==original:
        return {m:big for m in METHODS}
    left,right=({d:r for r,(d,s) in enumerate(raw[tag][:100],1)} for tag in ("q","r"))
    rr=lambda d:sum(1/(60+tab[d]) for tab in (left,right) if d in tab)
    rrf=sorted(big,key=lambda d:(-rr(d),d))
    assert rrf[:len(f)]==v["x"]["F"]
    bodies={d:db[d][0]+"\n"+old.clip(db[d][1],144) for d in big}
    terms=content_order(v,rev,bodies,rrf)
    reserve=min((n-len(f))//2,ceil((n-len(f))/8))
    protected=f.copy()
    for lane,other in ((v["a"],v["b"]),(v["b"],v["a"])):
        exclusive=[d for d in lane if d not in other]
        need=max(0,reserve-len(f.intersection(exclusive)))
        protected.update([d for d in exclusive if d not in f][:need])
    def fill(keep,order):
        s=keep|set([d for d in order if d not in keep][:n-len(keep)])
        assert f<=s<=full and len(s)==n
        return [d for d in big if d in s]
    return dict(Base=v["candidates"][chosen],RRF=fill(f,rrf),Quota=fill(protected,rrf),
        Text=fill(f,terms),Dual=fill(protected,terms),Short=fill(f,sorted(rrf,key=lambda d:len(bodies[d]))),Large=big)

def source():
    checked(P/"protocol.md",PLAN)
    info=json.loads(checked(D/"frozen.json",FREEZE4))
    for name in ("depth.py","pinned.json",*[f"step{k}.json" for k in K]):
        assert digest(D/name)==info[name]
    locked=json.loads(checked(V/"locked.json",FREEZE5))
    selected=list(map(json.loads,checked(V/"decisions.jsonl",locked["files"]["decisions.jsonl"]).splitlines()))
    initial={}
    reform={}
    h=hashlib.sha256()
    for sub,check in SOURCES.items():
        for r in map(json.loads,checked(B/"runs"/sub/"initial.jsonl",check).splitlines()):
            initial[r["id"]]=r
        for row in map(json.loads,(B/"runs"/sub/"queries.jsonl").open()):
            i=row["id"]
            c=json.loads((B/"runs"/sub/"cloud"/f"q{i}.json").read_bytes())
            assert c["id"]==i
            reform[i]=c["r"]
            h.update(json.dumps([i,c["r"]],ensure_ascii=False).encode())
    assert h.hexdigest()=="9f94aadc20cad553bd6b0e328c7a6ee2180f4f0f12077afea01daf9cf0e1a697"
    return initial,reform,selected

def payload(i,q,docs,db):
    return pack(make(50,dict(i=i,q=q,candidates={50:docs}),db))

def main():
    initial,reform,selected=source()
    cases=dataset()
    db=old.corpus()
    allrows=[]
    jobs=[]
    count=Counter()
    changes=Counter()
    slots=Counter()
    bytesum=Counter()
    raw={k:hashlib.sha256() for k in K}
    nnew=0
    for v,r in zip(cases,selected,strict=True):
        i=v["i"]
        assert i==r["i"]
        k=K[r["Full"]]
        chosen=menus(v,k,initial[i],reform[i],db)
        prev={}
        for j in K:
            receipt=json.loads(prior(j,i).read_bytes())
            raw[j].update(pack(receipt))
            prev.setdefault(receipt["payload"],j)
        unique={}
        mapping={}
        for m in METHODS:
            docs=chosen[m]
            assert set(v["x"]["F"])<=set(docs)<=set(v["candidates"][50])
            assert len(docs)==len(set(docs))==len(chosen["Large" if m=="Large" else "Base"])
            changes[m]+=docs!=chosen["Base"]
            slots[m]+=len(docs)
            key=tuple(docs)
            if key not in unique:
                buf=payload(i,v["q"],docs,db)
                sig=sha(buf)
                # Keep the specific old call when depth aliases coincide.
                oldk=(k if docs==chosen["Base"] else 50 if docs==chosen["Large"] else prev.get(sig))
                if oldk is not None:
                    assert json.loads(prior(oldk,i).read_bytes())["payload"]==sig
                else:
                    jobs.append(dict(i=i,hash=sig,size=len(buf),ds=docs))
                unique[key]=dict(h=sig,k=oldk,n=len(buf),ds=docs)
            link=unique[key]
            if m=="Large" and link["k"]!=50:
                assert chosen["Large"]==chosen["Base"]
                link=dict(link,k=50)
                assert json.loads(prior(50,i).read_bytes())["payload"]==link["h"]
            mapping[m]=link
            count[m]+=link["k"] is None
            bytesum[m]+=link["n"]
        allrows.append(dict(i=i,k=k,g=r["group"],fold=r["fold"],maps=mapping))
    assert len(cases)==len(allrows)==1235 and len({j["hash"] for j in jobs})==len(jobs)
    assert all(raw[k].hexdigest()==json.loads((D/f"step{k}.json").read_bytes())["raw"] for k in K)
    assert [slots[m] for m in METHODS[:-1]]==[62054]*6 and changes["RRF"]==381
    seal(P/"menus.jsonl",b"".join(map(pack,allrows)))
    seal(P/"jobs.jsonl",b"".join(map(pack,jobs)))
    meta=dict(files={n:digest(P/n) for n in ("protocol.md","design.py","menus.jsonl","jobs.jsonl")},
              jobs=len(jobs),new_bytes=sum(j["size"] for j in jobs),changed=changes,slots=slots,
              potential_calls=count,bytes=bytesum,baseline_hashes=[FREEZE4,FREEZE5])
    seal(P/"plan.json",pack(meta))
    print(meta)
    print("plan",digest(P/"plan.json"))

if __name__=="__main__":
    main()
