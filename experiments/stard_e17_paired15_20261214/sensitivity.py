"""Post hoc diagnostics only. Does not change any prediction or exclusion in the primary score."""
from score17 import *

def run():
    s=read(ROOT/"summary.json")
    assert s["src"]["cases.json"]==sha(ROOT/"cases.json")
    g,old=references()
    cases=read(ROOT/"cases.json")
    paired=[x for x in cases if all(x[k]["state"]=="ok" for k in ARMS)]
    sub={k:metrics(paired,k) for k in ARMS}
    d={}
    for k in ARMS:
        prev=read(ROOT/(k+".json"))
        assert s["src"][k+".json"]==sha(ROOT/(k+".json"))
        group={}
        for n in ("base","E12P","E15"):
            gains=[]
            lost=[]
            common=[]
            for row in prev:
                i=row["qid"]
                base=set(row["base"] if n=="base" else old[n][i]) & g[i]
                final=set(row["ranking"]) & g[i]
                gains.extend([i,u] for u in sorted(final-base))
                lost.extend([i,u] for u in sorted(base-final))
                common.extend([i,u] for u in sorted(final&base))
            assert len(gains)+len(common)==s["metrics"][k]["10"]["matched"]
            group[n]=dict(new=gains,lost=lost,shared=len(common))
        d[k]=group
    terms={str(x["qid"]):(len(x["rank"]["H"])-len(x["rank"]["A"]))/x["num"]/len(cases) for x in cases}
    assert abs(sum(terms.values())-(s["metrics"]["H"]["10"]["macro"]-s["metrics"]["A"]["10"]["macro"]))<1e-9
    out=dict(method=sha(ROOT/"sensitivity.py"),pinned=sha(ROOT/"summary.json"),both_completed=len(paired),joint=sub,
       contribution=terms,overlap=d)
    print(export("diagnostics.json",out),len(paired),{k:v["10"] for k,v in sub.items()},d)
if __name__=="__main__":
    run()
