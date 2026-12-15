"""Post hoc bottleneck check. No labels used to construct alternative pools.
Only candidate coverage, no invented reranker scores or cost estimates.
"""
from collections import Counter,defaultdict
from prepare import P,B,D,K,pack,json,seal,old,dataset
from controller_run import preaudit

def variants(v,rank,chosen):
    a,b=({d:j for j,(d,_) in enumerate(rank[side][:100],1)} for side in ("q","r"))
    short=set(v["candidates"][chosen])
    full=set(v["candidates"][50])
    keep=set(v["x"]["F"])
    def rr(d):
        return sum(1/(60+tab[d]) for tab in (a,b) if d in tab)
    def fixed(score):
        remaining=sorted(full-keep,key=score)
        pool=keep|set(remaining[:len(short)-len(keep)])
        assert len(pool)==len(short) and keep<=pool<=full
        return pool
    return dict(current=short,rrf=fixed(lambda d:(-rr(d),d)),
                best=fixed(lambda d:(min(a.get(d,999),b.get(d,999)),-rr(d),d)))

def run():
    x,obs=preaudit()
    routes=list(map(json.loads,(P/"decisions.jsonl").open()))
    src={r["id"]:r for part in ("pilot100","rest1135") for r in
         map(json.loads,(B/"runs"/part/"initial.jsonl").open())}
    menu=dataset()
    db=old.corpus()
    variants_by_q={}
    for v,r in zip(menu,routes,strict=True):
        assert v["i"]==r["i"]
        k=K[r["Full"]]
        variants_by_q[v["i"]]=variants(v,src[v["i"]],k)
    gold=defaultdict(set)
    for row in (B/"data/qrels.train.tsv").read_text().splitlines():
        i,_,d,y=map(int,row.split())
        gold[i].add(d)
    result=defaultdict(Counter)
    for row,r in zip(obs,routes,strict=True):
        i=r["i"]
        actions=row["actions"]
        big=set(actions[3]["hit"])
        g=gold[i]
        allp=variants_by_q[i]
        h0=allp["current"]&g
        for key,pool in allp.items():
            c=result[key]
            found=pool&g
            possible=min(10,len(found))/len(g)
            c["perfect_all"]+=possible/len(routes)
            c["perfect_shallow"]+=(possible if r["Full"]!=3 else len(big)/len(g))/len(routes)
            c["miss_vs_50"]+=len(big-pool)
            c["empty_vs_50"]+=int(bool(big) and not found)
            c["added"]+=len(found-h0)
            c["removed"]+=len(h0-found)
            c["changed"]+=int(pool!=allp["current"])
            c["slots"]+=len(pool)
            c["chars"]+=sum(len(db[d][0])+len(old.clip(db[d][1],144)) for d in pool)
    summary=json.loads((P/"summary.json").read_bytes())
    audit=json.loads((P/"audit.json").read_bytes())
    assert abs(result["current"]["perfect_all"]-audit["diagnostics"]["Full"]["pool_ceiling"])<1e-9
    threshold=summary["Fixed50"]["recall"]-.01
    for v in result.values():
        assert v["slots"]==result["current"]["slots"]
    info=dict(tag="posthoc_pool_only",threshold=threshold,methods=result)
    print(info)
    seal(P/"ceiling.json",pack(info))
if __name__=="__main__":
    run()
