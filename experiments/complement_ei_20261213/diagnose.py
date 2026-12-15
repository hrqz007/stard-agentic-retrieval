"""Post-score descriptive audit of Dual minus Base. No query texts or API calls."""
import io
import csv
from math import comb
from collections import Counter
from measure import cases,P,pack,seal,json

def main():
    rows,_=cases()
    def lane(z,d):
        if d in z["left"] and d in z["right"]:
            return "both"
        return "original" if d in z["left"] else "rewrite"
    c=Counter()
    log=io.StringIO()
    w=csv.writer(log,lineterminator="\n")
    w.writerow(["qid","fold","k","docid","source50","effect","stage","labels","hits_base","hits_dual","hits_rrf","hits_quota","hits_text","hits_large"])
    for z in sorted(rows,key=lambda z:z["i"]):
        r=z["items"]
        b,a=r["Base"],r["Dual"]
        for h,x,y in [("added",a,b),("removed",b,a)]:
            for d in x["menu"]-y["menu"]:
                c["slots_"+h+"_"+lane(z,d)]+=1
        c["recovered"]+=int(bool(a["hits"]) and not b["hits"])
        c["emptied"]+=int(bool(b["hits"]) and not a["hits"])
        c["pool_recovers"]+=int(bool(a["pool"]) and not b["pool"])
        c["pool_empty"]+=int(bool(b["pool"]) and not a["pool"])
        c["shared_invalid"]+=int(a["invalid"] or b["invalid"])
        c["both_valid_gain"]+=(a["recall"]-b["recall"]) if not (a["invalid"] or b["invalid"]) else 0.
        for d in sorted(a["hits"]^b["hits"]):
            win=d in a["hits"]
            stage="pool" if (d not in (b if win else a)["menu"]) else "ranking"
            w.writerow([z["i"],z["fold"],z["k"],d,lane(z,d),"gain" if win else "loss",stage,len(z["labels"]),
                       *[len(r[m]["hits"]) for m in ("Base","Dual","RRF","Quota","Text","Large")]])
    diff=c["recovered"]+c["emptied"]
    c["descriptive_mcnemar_p"]=min(1,2*sum(comb(diff,k) for k in range(1+min(c["recovered"],c["emptied"])))/2**diff)
    c["both_valid_n"]=len(rows)-c["shared_invalid"]
    c["both_valid_gain"]/=c["both_valid_n"]
    assert c["recovered"]==12 and c["emptied"]==4
    assert len(log.getvalue().splitlines())==45
    seal(P/"movement.csv",log.getvalue().encode())
    seal(P/"diagnosis.json",pack(c))
    print(dict(c))
    print(log.getvalue())
if __name__=="__main__":
    main()
