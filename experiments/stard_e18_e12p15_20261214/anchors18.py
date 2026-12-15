"""Record corpus locations, not generated quotes. No label or API access."""
from agent18 import *

def audit():
    seal=read(ROOT/"sealed.json")
    db=SafeLibrary()
    out=[]
    for arm in ARMS:
        for i in IDS:
            name=f"{arm}_{i}.json"
            assert sha(ROOT/name)==seal["outcomes"][name]
            y=read(ROOT/name)
            for stage,checks in (("check",y["checks"]),("verify",y["rechecked"] if y["extra"] else None)):
                if checks is None:
                    continue
                c=next(x for x in y["log"] if x["stage"]==stage and not x["error"])
                rec=read(ROOT/"calls"/(c["slot"]+"_"+str(i)+".json"))
                raw=normalize_action(rec["raw"])[0]["rows"]
                for j,((state,key,quote,query),src) in enumerate(zip(checks,raw,strict=True),1):
                    assert [state,key,query]==src
                    if not key:
                        continue
                    d,s=key.split(":")
                    docid=y["mapping"][int(d[1:])-1]
                    body=db.articles[docid][1]
                    parts=segments(d,body)
                    n=int(s[1:])-1
                    assert parts[n][0]==key
                    start=sum(len(t) for k,t in parts[:n])
                    end=start+len(parts[n][1])
                    assert body[start:end]==quote and quote.strip()
                    out.append([arm,i,stage,j,key,docid,start,end])
    proof=dict(seal=sha(ROOT/"sealed.json"),corpus=read(base.BASE/"index.json")["sources"]["data/corpus.jsonl"],
               program=sha(ROOT/"anchors18.py"),columns=["arm","qid","stage","issue_1based","key","doc_id","start","end_exclusive"],
               offset="0-based Unicode code points in corpus content",rows=out)
    if not (ROOT/"anchors.json").exists():
        save(ROOT/"anchors.json",proof)
    assert read(ROOT/"anchors.json")==proof
    print("Verified server-extracted citations:",len(out),"unique spans",len({tuple(x[-3:]) for x in out}))
if __name__=="__main__":
    audit()
