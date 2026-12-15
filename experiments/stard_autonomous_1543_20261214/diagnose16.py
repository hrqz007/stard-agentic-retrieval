"""Anonymized, post-scoring diagnostics restricted to the five reviewed cases."""
from review16 import *

def main():
    s=read(P/"summary.json")
    assert all(hashfile(B/n)==h for n,h in s["sources"].items())
    g,others=compare_inputs()
    db=SafeLibrary()
    qs=inputs()
    details=[]
    cost=[]
    for i in sample():
        r=read(R/f"trace_{i}.json")
        first=read(P/f"trace_{i}.json")
        original=[x[0] for x in db.search(qs[i])]
        if r["history"][0]["tool"]=="original":
            assert original[:20]==r["mapping"][:20]
        def position(rank,d):
            return rank.index(d)+1 if d in rank else None
        def step(trace,d):
            for h in trace["history"]:
                if "depth" in h and d in [trace["mapping"][a-101] for a in h["refs"]]:
                    return h["step"]
        labels=[dict(doc=d,title=db.articles[d][0],raw_at_200=position(original,d),
            initial_step=step(first,d),step=step(r,d),ranking=position(r["ranking"],d),
            E12P=position(others["E12P"][i],d),E15=position(others["E15"][i],d)) for d in sorted(g[i])]
        for c in r["calls"]:
            folder=R if c["source"]=="repair" else P
            response=read(folder/"calls"/(c["slot"]+"_"+str(i)+".json"))
            assert response["payload"]==c["payload"]
            cost.append(response["charge"])
        result=dict(qid=i,labels=labels,reviewed=[r["mapping"][a-101] for a in r["opened"]],
            top10=r["ranking"],focus=[a["focus"] for a in r["history"]])
        details.append(result)
    proof=dict(summary=hashfile(P/"summary.json"),audit=hashfile(P/"diagnose16.py"),
        effective_steps=len(cost),effective_charge=fsum(cost),examples=details)
    if not (P/"evidence.json").exists():
        save(P/"evidence.json",proof)
    assert read(P/"evidence.json")==proof
    print("checked",hashfile(P/"evidence.json"),proof["effective_steps"],proof["effective_charge"])
if __name__=="__main__":
    main()
