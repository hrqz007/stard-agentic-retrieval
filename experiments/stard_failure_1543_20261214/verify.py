"""Independent per-target rank and word-overlap checks, using original STARD qrels."""
import sys,json,hashlib,math,gzip
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime
P=Path(__file__).resolve().parent
B=P.parent
sys.path[:0]=[str(B/"src"),str(B/"stard_all_gold_v3_20261213")]
import read_sources,rank
rank.tok.tmp_dir=str(P)

def filehash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def rows(p):
    with p.open() as f:
        yield from map(json.loads,f)

def terms(q):
    return set(w for w,*_ in rank.words(rank.normalize(q)))

def verify():
    assert filehash(P/"score_receipt.json")=="a4db0e2da2b8ac2563b8541fa8fa48faaff9878a743465e15af0ca9f7ca15c24"
    for n,h in json.loads((P/"score_receipt.json").read_bytes())["files"].items():
        assert filehash(P/n)==h
    qs,ans,docs=read_sources.inputs()
    expected=json.loads((P/"summary.json").read_bytes())
    cases={r["qid"]:r for r in rows(P/"cases.jsonl")}
    targets={(r["qid"],r["doc"]):r for r in rows(P/"targets.jsonl")}
    assert len(targets)==sum(map(len,ans.values()))==2717
    assert len(cases)==1543 and cases.keys()==qs.keys()
    articles={i:{w for w,*_ in rank.words(rank.normalize(x["name"])+"\n"+rank.normalize(x["content"]))}
              for i,x in docs.items()}
    raw={}
    txt={}
    for sub in ("pilot100","rest1135"):
        root=B/"runs"/sub
        for q in rows(root/"queries.jsonl"):
            i=q["id"]
            txt[i]=(q["q"],json.loads((root/"cloud"/f"q{i}.json").read_bytes())["r"])
        for r in rows(root/"initial.jsonl"):
            raw[r["id"]]=([a for a,s in r["q"]],[a for a,s in r["r"]])
    for v in rows(B/"frozen_dev_ei_20261213/pools.jsonl"):
        txt[v["i"]]=(v["q"],v["r"])
        raw[v["i"]]=tuple([d for d,s in v["raw"][side]] for side in ("q","r"))
    assert raw.keys()==txt.keys()==qs.keys()
    stats=defaultdict(list)
    cls,tail,missing=Counter(),Counter(),Counter()
    seen=set()
    inf=55349
    with gzip.open(P/"tail.jsonl.gz","rt") as f:
        for i,a,b in map(json.loads,f):
            assert i not in seen
            seen.add(i)
            o,r=raw[i]
            score=defaultdict(float)
            for lst in (o,r):
                for j,d in enumerate(lst[:100],1):
                    score[d]+=1/(60+j)
            fo=sorted(score,key=lambda d:(-score[d],d))[:10]
            allr=[o+a,r+b,fo]
            lookup=[{d:j+1 for j,d in enumerate(seq)} for seq in allr]
            assert all(len(t)==len(s) for t,s in zip(lookup,allr))
            qterms=[terms(v) for v in txt[i]]
            m=len(ans[i])
            mins=[]
            vec={x:[] for x in "ORUCF"}
            for d in ans[i]:
                u,v,w=[t.get(d,0) for t in lookup]
                t=targets[i,d]
                assert (u,v,w)==(t["original"],t["rewrite"],t["fusion10"])
                assert t["title"]==docs[d]["name"]
                # Positive BM25 scores require and suffice for a shared indexed token here.
                assert bool(u)==bool(articles[d]&qterms[0]) and bool(v)==bool(articles[d]&qterms[1])
                best=min(u or inf,v or inf)
                eff=1 if w else best
                mins.append(eff)
                for key,vv in zip("ORUCF",[u or inf,v or inf,best,eff,w or inf]):
                    vec[key].append(vv)
                if eff>200:
                    missing["both_no_term" if best==inf else "ranked_below_200"]+=1
            for key,values in vec.items():
                for k in expected["metrics"][key]:
                    h=sum(j<=int(k) for j in values)
                    stats[key,k].append((m,h))
                    if key=="C": assert h==cases[i]["h"][k]
            end=max(mins)
            assert (end if end<inf else 0)==cases[i]["depth_needed"]
            c="A" if end<=50 else "B" if end<=100 else "C" if end<=200 else "D" if min(mins)<=200 else "E"
            t=("covered" if end<=200 else "to500" if end<=500 else "to1000" if end<=1000 else
               "farther" if end<inf else "no_term_some" if min(mins)<inf else "no_term_any")
            assert c==cases[i]["group"] and t==cases[i]["tail"]
            cls[c]+=1
            tail[t]+=1
    assert seen==qs.keys() and cls==expected["hist"]["classes"] and tail==expected["hist"]["tails"]
    for (key,k),vals in stats.items():
        result=expected["metrics"][key][k]
        assert result["full"]==sum(m==h for m,h in vals)
        assert result["part"]==sum(0<h<m for m,h in vals)
        assert result["zero"]==sum(h==0 for m,h in vals)
        assert sum(h for m,h in vals)==result["links"]
        assert abs(math.fsum(h/m for m,h in vals)/len(qs)-result["macro"])<1e-12
        assert abs(math.fsum(min(10,h)/m for m,h in vals)/len(qs)-result["upper"])<1e-12
    obj=dict(completed=datetime.now().astimezone().isoformat(),script=filehash(Path(__file__)),
             n=len(seen),relations=len(targets),word_checks=2*len(targets),tables=len(stats),
             classes=cls,tails=tail,missing200=missing,ok=True)
    with (P/"verified.json").open("x") as f:
        f.write(json.dumps(obj,sort_keys=True)+"\n")
    (P/"verified.json").chmod(0o444)
    print(obj,filehash(P/"verified.json"))

if __name__=="__main__":
    verify()
