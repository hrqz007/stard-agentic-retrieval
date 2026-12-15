"""Paired cluster bootstrap. Grouping is never used to split or filter questions."""
from collections import Counter,defaultdict
from math import fsum
import unicodedata,random

SEED=20261214
REPS=10000

def clusters(texts):
    parent=list(range(len(texts)))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    size=[]
    post=defaultdict(list)
    for i,q in enumerate(texts):
        x="".join(c for c in unicodedata.normalize("NFKC",q).casefold() if c.isalnum())
        gs={x[t:t+2] for t in range(len(x)-1)} or {x}
        size.append(len(gs))
        cnt=Counter()
        for g in gs:
            cnt.update(post[g])
            post[g].append(i)
        for j,n in cnt.items():
            if 9*n>=4*(size[i]+size[j]):
                a,b=root(i),root(j)
                parent[max(a,b)]=min(a,b)
    groups=defaultdict(list)
    for i in range(len(texts)):
        groups[root(i)].append(i)
    return list(groups.values())

def paired(q,d):
    assert len(q)==len(d)
    g=clusters(q)
    n=len(g)
    sizes=[len(row) for row in g]
    delta=[fsum(d[i] for i in row) for row in g]
    rng=random.Random(SEED)
    samples=[]
    for j in range(REPS):
        ids=rng.choices(range(n),k=n)
        samples.append(fsum(delta[i] for i in ids)/sum(sizes[i] for i in ids))
    samples.sort()
    def pct(p):
        i,t=divmod(p*(REPS-1),1.)
        i=int(i)
        return samples[i]*(1-t)+samples[i+1]*t
    return dict(seed=SEED,reps=REPS,groups=n,sizes=Counter(sizes),delta=fsum(d)/len(d),
                lower=pct(.025),upper=pct(.975))
