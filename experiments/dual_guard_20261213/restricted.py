"""Post-hoc: cap each more permissive reranker at one change; no new data."""
from score import HERE,SETTINGS,load,measures,encode,write_once
from contrast import paired

def capped(f,ref):
    # Adopt the first new result and evict the lowest-ranked F item that ref drops.
    u=next((d for d in ref if d not in f),None)
    v=next((d for d in reversed(f) if d not in ref),None)
    if u is None:
        assert v is None
        return f
    return [u if d==v else d for d in f]

def main():
    group=load()[SETTINGS[0]]
    sets=[]
    for v in group:
        x=v["x"]
        f=x["F"]
        outputs=dict(F=f,O=x["O"],R=x["R"],D3=x["D3"])
        for name in ("RR_O","RR_R","Max","Sum"):
            cap=capped(f,x[name])
            outputs[name+"1"]=cap
            outputs[name+"1_match"]=cap if x["D3"]!=f else f
        sets.append(dict(x=outputs,g=v["g"]))
    score=measures(sets)
    comparison={}
    for m,d in score.items():
        if m in ("O","R"):
            continue
        assert d["changed"]==d["moved"]
        print(m,d["changed"],d["plus"],d["minus"],d["recall"],d["ndcg"],flush=True)
        if m not in ("D3","F"):
            differences=[]
            for v in sets:
                g,x=v["g"],v["x"]
                differences.append((len(set(x["D3"])&g)-len(set(x[m])&g))/len(g))
            comparison[m]=paired(differences)
    write_once(HERE/"restricted.json",encode(dict(metrics=score,delta_D3_minus_control=comparison)))

if __name__=="__main__":
    main()
