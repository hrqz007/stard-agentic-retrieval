"""Extract only first-stage features. No qrels, reranker results or usage records."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import math
import re
import random
import sys
import time
import unicodedata

P=Path(__file__).resolve().parent
B=P.parent
D=B/"depth_agent_20261213"
sys.path.insert(0,str(D))
from depth import K,checked,dataset,old,make,pack,digest,sha,seal,SOURCES

SEED=20261213
LOCK="ba0619564e2fbb3f05dcc8e452645d700006e30b9061fcef996322aad5cf2f94"
def norm(text):
    return "".join(c for c in unicodedata.normalize("NFKC",text).casefold() if c.isalnum())

def grams(q):
    return {q[i:i+2] for i in range(len(q)-1)} or {q}

def grouped(queries):
    """Connected components of exact or >=.80 Jaccard bigram matches."""
    texts=[norm(q) for q in queries]
    sets=[grams(q) for q in texts]
    parent=list(range(len(sets)))
    def find(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    postings=defaultdict(list)
    edges=[]
    for i,s in enumerate(sets):
        inter=Counter()
        for t in s:
            inter.update(postings[t])
            postings[t].append(i)
        for j,n in inter.items():
            if 9*n >= 4*(len(s)+len(sets[j])):
                edges.append((i,j))
                u,v=find(i),find(j)
                parent[max(u,v)]=min(u,v)
    groups=[find(i) for i in range(len(sets))]
    units=sorted(set(groups))
    random.Random(SEED).shuffle(units)
    freq=Counter(groups)
    counts=[0]*5
    folds={}
    for u in sorted(units,key=lambda u:-freq[u]):
        f=counts.index(min(counts))
        folds[u]=f
        counts[f]+=freq[u]
    split=[folds[g] for g in groups]
    assert all(split[i]==split[j] for i,j in edges)
    return groups,split,dict(n=len(sets),folds=counts,groups=len(units),edges=len(edges),
        max_group=max(freq.values()),exact_extra=len(texts)-len(set(texts)))

def score_features(arr):
    s=[v for _,v in arr[:51]]
    assert len(s)>0 and s==sorted(s,reverse=True)
    s+= [0.]*(51-len(s))
    z=max(s[0],1e-8)
    return [math.log1p(z), (s[0]-s[1])/z]+[val for k in (3,10,20,30,50)
             for val in (s[k-1]/z,(s[k-1]-s[k])/z)]

def signals(v,initial,db):
    q=norm(v["q"])
    a,b=v["a"],v["b"]
    pure=[len(q),len(grams(q)),int(bool(re.search(r"\d",q)))]
    pure+=score_features(initial["q"])+score_features(initial["r"])
    shared=[len(set(a[:k])&set(b[:k]))/k for k in (1,3,10,20,30,50)]
    shared+=[len(set(a[:k])&set(b[:s]))/k for k,s in ((3,10),(10,30),(10,50))]
    shared+=[len(set(b[:k])&set(a[:s]))/k for k,s in ((3,10),(10,30),(10,50))]
    # Character support, title concentration, and newly surfaced statutes.
    qterms=grams(q)
    title={}
    overlap={}
    for d in v["candidates"][50]:
        name,body=db[d]
        title[d]=re.sub(r"第[〇零一二三四五六七八九十百千万两0-9]+条.*$","",name)
        overlap[d]=len(grams(norm(name+old.clip(body,144)))&qterms)/len(qterms)
    context=[]
    prev=set()
    for k in K:
        pool=v["candidates"][k]
        titles=Counter(title[d] for d in pool)
        new=[overlap[d] for d in pool if d not in prev]
        context.extend((len(titles)/len(pool),max(titles.values())/len(pool),
                        max(new,default=0),sum(new)/max(1,len(new)),
                        sum(len(old.clip(db[d][1],144)) for d in pool)/len(pool)))
        prev=set(pool)
    rule=next((k for k in K if len(set(a[:k])&set(b[:k]))*5>=3*k and set(a[:3])&set(b[:3])),50)
    sizes=[len(pack(make(k,v,db))) for k in K]
    assert sizes==sorted(sizes)
    return dict(i=v["i"],pure=pure,shared=shared,context=context,rule=rule,sizes=sizes)

def main():
    frozen=json.loads(checked(D/"frozen.json",LOCK))
    for f,h in frozen.items():
        assert digest(D/f)==h,f
    cases=dataset()
    initial={r["id"]:r for b,h in SOURCES.items() for r in
        map(json.loads,checked(B/"runs"/b/"initial.jsonl",h).splitlines())}
    db=old.corpus()
    groups,split,meta=grouped([v["q"] for v in cases])
    assert len(cases)==len(initial)==1235
    start=time.perf_counter()
    rows=[]
    for v,g,f in zip(cases,groups,split,strict=True):
        rows.append(dict(**signals(v,initial[v["i"]],db),fold=f,group=g))
    elapsed=time.perf_counter()-start
    seal(P/"features.jsonl",b"".join(pack(r) for r in rows))
    meta.update(features=digest(P/"features.jsonl"),source=LOCK,script=digest(P/"prepare.py"),
                dimensions={k:len(rows[0][k]) for k in ("pure","shared","context")})
    seal(P/"split.json",pack(meta))
    print(meta,"feature_ms_per_query",round(1000*elapsed/len(cases),4))
if __name__=="__main__":
    main()
