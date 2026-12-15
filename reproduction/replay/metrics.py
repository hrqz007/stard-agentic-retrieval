"""Recompute manuscript tables from sealed rankings. Python standard library only."""
from collections import Counter, defaultdict
from math import fsum
from random import Random

from boot_groups import REPS, SEED
from schema import METHODS, PILOT, N, NDOC, docs, fields, fusion, number, require, validate

CONTRASTS = (("F","P",10), ("P","E12P",10), ("F","E12P",10), ("P","E12",10),
             ("F","E12",10), ("R","E12P",5), ("P","R",5), ("F","P",5))


def result(ids,g):
    pos=[j for j,d in enumerate(ids,1) if d in g]
    return dict(top1=int(1 in pos),recall5=sum(v<=5 for v in pos)/len(g),
                recall10=len(pos)/len(g),mrr10=1/pos[0] if pos else 0,
                hit10=int(bool(pos)),complete10=int(len(pos)==len(g)),
                matches5=sum(v<=5 for v in pos),matches10=len(pos))


def summary(records):
    return {key:(sum if key.startswith("matches") else lambda a:fsum(a)/len(records))(
            z[key] for z in records) for key in records[0]}


def bootstrap(groups,columns,reps):
    # Same near-duplicate-group draws for every paired contrast.
    rng=Random(SEED)
    groups=list(groups.values())
    n=len(groups)
    sizes=list(map(len,groups))
    delta=[[fsum(values[i] for i in group) for group in groups] for values in columns]
    samples=[[] for _ in columns]
    for _ in range(reps):
        ids=rng.choices(range(n),k=n)
        total=sum(sizes[i] for i in ids)
        for data,target in zip(delta,samples):
            target.append(fsum(data[i] for i in ids)/total)

    def pct(samples,p):
        index,fraction=divmod(p*(reps-1),1.)
        j=int(index)
        return samples[j]*(1-fraction)+samples[j+1]*fraction

    for sample in samples:
        sample.sort()
        yield pct(sample,.025),pct(sample,.975)


def explain(arm,ranking,pool,truth,reference,trace):
    first,available=pool
    top=set(ranking)
    selected=set(ranking[:5])
    later=available-first
    ref,ref5=set(reference),set(reference[:5])
    return dict(first=len(first),candidates=len(available),initial_gold=len(first&truth),
                pool_gold=len(available&truth),unseen=len(truth-available),
                seen_not_selected=len((truth&available)-top),later_gold=len(later&truth),
                later_selected=len(later&truth&top),later_top5=len(later&truth&selected),
                vs_seed_new10=len((top-ref)&truth),vs_seed_lost10=len((ref-top)&truth),
                vs_seed_moved_up5=len((selected-ref5)&ref&truth),
                vs_seed_outside_to5=len((selected-ref)&truth),vs_seed_lost5=len((ref5-selected)&truth),
                searches=sum("ids" in ev for ev in trace["events"]),
                audits=sum(ev["op"] in ("audit","check","verify") for ev in trace["events"]),
                calls=sum(x[2] for x in trace["calls"]),repairs=sum(x[1]-1 for x in trace["calls"]))


def score(rows,labels,fixture=False):
    size=len(rows)
    require(size==len(labels) and (2<=size<50 if fixture else size==N),"wrong assessment size")
    gold=[]
    groups=defaultdict(list)
    for i,x in enumerate(labels):
        fields(x,"qid positive_ids group")
        require(number(x["qid"],0,size-1)==i,"label order")
        root=number(x["group"],0,i)
        require(labels[root]["group"]==root,"invalid cluster")
        groups[root].append(i)
        gold.append(set(docs(x["positive_ids"],1,NDOC)))
    if not fixture:
        require(sum(map(len,gold))==2717 and len(set().union(*gold))==1445,"judgment count")
    details=[]
    mechanisms=[]
    outcomes=defaultdict(list)
    for i,(row,g) in enumerate(zip(rows,gold,strict=True)):
        require(row["qid"]==i,"duplicate, missing or unsorted predictions")
        ranks,pools=validate(row)
        for arm in METHODS:
            m=result(ranks[arm],g)
            outcomes[arm].append(m)
            details.append(dict(qid=i,method=arm,**m))
            if arm not in pools:
                continue
            ev=explain(arm,ranks[arm],pools[arm],g,ranks["E12P"],row[arm]["trace"])
            require(ev["unseen"]+ev["seen_not_selected"]+m["matches10"]==len(g),"coverage mismatch")
            require(m["matches5"]-outcomes["E12P"][-1]["matches5"]==
                    ev["vs_seed_moved_up5"]+ev["vs_seed_outside_to5"]-ev["vs_seed_lost5"],"flow mismatch")
            mechanisms.append(dict(qid=i,method=arm,**ev))
        seed=row["seed"]
        a,b=fusion(seed["strict7"],seed["strict6"])
        outcomes["E12_strict"].append(result(a,g))
        outcomes["E12P_strict"].append(result(b,g))

    table=[]
    for arm,values in outcomes.items():
        for view,idx in [("all",list(range(size))),("without_pilot",[i for i in range(size) if i not in PILOT])]:
            table.append(dict(method=arm,scope=view,n=len(idx),**summary([values[i] for i in idx])))
    cols=[]
    for a,b,k in CONTRASTS:
        key="recall"+str(k)
        cols.append([l[key]-r[key] for l,r in zip(outcomes[a],outcomes[b])])
    reps=100 if fixture else REPS
    compare=[]
    for (a,b,k),col,(low,high) in zip(CONTRASTS,cols,bootstrap(groups,cols,reps),strict=True):
        compare.append(dict(left=a,right=b,k=k,delta=fsum(col)/size,lower=low,upper=high,
                            wins=sum(x>0 for x in col),ties=col.count(0),losses=sum(x<0 for x in col),
                            groups=len(groups),seed=SEED,reps=reps))
    behavior=[]
    for a in ("P","R","F"):
        sums=Counter()
        for z in mechanisms:
            if z["method"]==a:
                sums.update({k:v for k,v in z.items() if k not in ("qid","method")})
        stops=Counter(z[a]["trace"]["stop"] for z in rows)
        behavior.append(dict(method=a,invalid=stops["invalid"],limit=stops["limit"],
                             autonomous=stops["autonomous"],fixed=stops["fixed"],**sums))
    return {"main.csv":table,"paired.csv":compare,"per_query.csv":details,
            "origins.csv":mechanisms,"behavior.csv":behavior}
