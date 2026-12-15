"""Descriptive checks of paired ranks and the old autonomous arm. No network."""
from score_r import *

def main():
    s=read(ROOT/"summary.json")
    assert s["orders"]==sha(ROOT/"orders.json") and s["cases"]==sha(ROOT/"cases.json")
    orders=read(ROOT/"orders.json")
    cases=read(ROOT/"cases.json")
    assert [x["qid"] for x in orders]==[x["qid"] for x in cases]==IDS
    leave={}
    for k in [5,10]:
        for x,y in [("P","R"),("R","E12P"),("P","E12P")]:
            def gap(data):
                return metrics(data,x)[str(k)]["macro"]-metrics(data,y)[str(k)]["macro"]
            diff={str(i):gap([v for v in cases if v["qid"]!=i]) for i in IDS}
            leave[f"{x}-{y}@{k}"]=dict(low=min(diff.values()),high=max(diff.values()),all=gap(cases),
                    low_ids=[i for i,v in diff.items() if abs(v-min(diff.values()))<1e-10])
    hist={}
    for arm in ("A","H"):
        macro=[]
        fails=[]
        n=0
        upper=[]
        eligible=[]
        hit=0
        for y in orders:
            i=y["qid"]
            f=e.PREV/f"{arm}_{i}.json"
            assert sha(f)==e.LAST[f.name]
            v=read(f)
            gold=set(y["labels"])
            first=len(gold.intersection(v["mapping"][:v["initial"]]))
            found=len(gold.intersection(v["mapping"]))
            good=len(gold.intersection(v["ranking"]))
            eligible.append(first/len(gold))
            upper.append(found/len(gold))
            macro.append(good/len(gold))
            n+=found
            hit+=good
            if v["status"]!="ok":
                assert not v["ranking"]
                fails.append(dict(qid=i,stage=v["status"].split(":")[0],found=found,labels=len(gold)))
        hist[arm]=dict(initial=fsum(eligible)/15,pool=fsum(upper)/15,recall10=fsum(macro)/15,
            found=n,matched=hit,failed=fails,
            if_only_failures_perfect=(fsum(macro)+fsum(f["found"]/f["labels"] for f in fails))/15)
    same=[v for v in cases if v["same_input"]]
    counts=dict(same_input=len(same),different_order=sum(not x["equal_rank"] for x in same),
        different_top5=sum(not x["equal_top5_set"] for x in same),
        different_hits=sum(x["pos"]["R"]!=x["pos"]["P"] for x in same))
    x=dict(summary=sha(ROOT/"summary.json"),audit=sha(ROOT/"review_r.py"),e17=sha(e.PREV/"FINAL.sha256"),historical=hist,
        repeat=counts,leave_one_out=leave)
    print(export("review.json",x),hist,counts,leave)
if __name__=="__main__":
    main()
