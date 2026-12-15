"""Cross-fit depth decisions. No test-time use of reranker tokens, flags, ids or labels."""
from replay import inputs, K, P, json, checked, pack, seal, digest
from ridge import fit,predict,choose,calibrate
from collections import Counter
from time import perf_counter
PAIR="31ff2edd507483611747328b694d5cfb53b5ce2ab7865e1b847fc4b3369d4494"
DIMS={"CostOnly":0,"Scores":27,"Overlap":39,"Full":59}
GOALS={"Full":.78,"Budget58":.58,"Budget68":.68,"Budget88":.88}

def preaudit():
    for f,h in json.loads(checked(P/"paired.json",PAIR)).items():
        assert digest(P/f)==h
    x=inputs()
    out=list(map(json.loads,(P/"outcomes.jsonl").open()))
    assert len(x)==len(out)==1235 and [r["i"] for r in x]==[o["i"] for o in out]
    return x,out

def vector(v):
    x=v["pure"]+v["shared"]+v["context"]
    assert len(x)==59
    return x

def estimate(v,coef):
    return [a*b for a,b in zip(v["sizes"],coef,strict=True)]

def train(sample,dim):
    xx=[vector(v) for v,o in sample]
    labels=[[o["actions"][-1]["recall"]-u["recall"] for u in o["actions"]] for v,o in sample]
    coef=[sum(o["actions"][j]["tokens"] for v,o in sample)/sum(v["sizes"][j] for v,o in sample)
          for j in range(4)]
    return fit(xx,labels,dim),coef

def route(v,bundle):
    est=predict(bundle["model"],vector(v))
    cost=estimate(v,bundle["coef"])
    return {m:choose(est,cost,p) for m,p in bundle["prices"].items()}

def run():
    x,obs=preaudit()
    doors=[dict(i=v["i"],fold=v["fold"],group=v["group"],Rule=K.index(v["rule"])) for v in x]
    assert all(len({r["fold"] for r in x if r["group"]==g})==1 for g in {v["group"] for v in x})
    params={}
    start=perf_counter()
    for outer in range(5):
        test=[j for j,v in enumerate(x) if v["fold"]==outer]
        train_idx=[j for j,v in enumerate(x) if v["fold"]!=outer]
        assert len(test)==247 and not {x[j]["group"] for j in test}&{x[j]["group"] for j in train_idx}
        # Only this outer training partition supplies targets and token rates.
        local=[(x[j],obs[j]) for j in train_idx]
        params[outer]={}
        for label,dim in DIMS.items():
            cv=[]
            for inner in range(5):
                if inner==outer:
                    continue
                pool=[(v,o) for v,o in local if v["fold"]!=inner]
                val=[v for v,o in local if v["fold"]==inner]
                assert len(pool)==741 and len(val)==247
                model,coef=train(pool,dim)
                cv.extend((predict(model,vector(v)),estimate(v,coef)) for v in val)
            assert len(cv)==len(local)==988
            budgets=GOALS if label=="Full" else {label:.78}
            prices={m:calibrate(cv,b) for m,b in budgets.items()}
            model,coef=train(local,dim)
            bundle=dict(model=model,coef=coef,prices=prices)
            params[outer][label]=bundle
            for j in test:
                doors[j].update(route(x[j],bundle))
    elapsed=perf_counter()-start
    assert all(set(d)=={"i","fold","group","Rule",*DIMS,*GOALS} for d in doors)
    seal(P/"controller.json",pack(params))
    seal(P/"decisions.jsonl",b"".join(pack(d) for d in doors))
    counts={tag:dict(Counter(K[d[tag]] for d in doors)) for tag in ("Rule","CostOnly","Scores","Overlap",*GOALS)}
    report=dict(counts=counts,files={f:digest(P/f) for f in ["ridge.py","controller_run.py","controller.json",
        "decisions.jsonl","paired.json"]},prices=[params[f]["Full"]["prices"]["Full"] for f in range(5)])
    seal(P/"locked.json",pack(report))
    print("locked",digest(P/"locked.json"),counts,round(elapsed,3))
    serves=[]
    for rep in range(5):
        t=perf_counter()
        for d,v in zip(doors,x,strict=True):
            assert route(v,params[v["fold"]]["Full"])["Full"]==d["Full"]
        serves.append(round(1e6*(perf_counter()-t)/len(x),3))
    print("us_per_query",serves)
if __name__=="__main__":
    run()
