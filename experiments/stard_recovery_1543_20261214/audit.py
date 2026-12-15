"""Cross-check observed lists and per-query effects directly against the frozen reference IDs."""
from pathlib import Path
from collections import Counter
from datetime import datetime
import json,hashlib,math,gzip
P=Path(__file__).resolve().parent
A=P.parent/"stard_visible_1543_20261214"
V=P.parent/"stard_failure_1543_20261214"
def fh(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()
def read(name):
    return json.loads((P/name).read_bytes())
def records(p):
    return list(map(json.loads,p.read_bytes().splitlines()))
def near(a,b):
    assert math.isclose(a,b,rel_tol=0,abs_tol=1e-10),(a,b)
def write(n,x):
    with (P/n).open("xb") as f:
        f.write((json.dumps(x,sort_keys=True,separators=(",",":"))+"\n").encode())
    (P/n).chmod(0o400)

def main(finalized=False):
    assert __debug__
    assert fh(V/"BASELINE.sha256")=="e4c88d61b65d2c539af966be9f43265805bcc31765247bf3ff85dd6fd931d6fe"
    prev={n:h for h,n in (s.split() for s in (V/"BASELINE.sha256").read_text().splitlines())}
    assert prev["cases.jsonl"]==fh(V/"cases.jsonl")
    labels={r["qid"]:r["doc_ids"] for r in records(V/"cases.jsonl")}
    ids=range(1543)
    assert set(labels)==set(ids) and sum(map(len,labels.values()))==2717
    preds=records(P/"predictions.jsonl")
    pools=records(A/"pools.jsonl")
    extra=records(P/"search.jsonl")
    routes=records(P/"routes.jsonl")
    fixed={n:records(A/f"pred_{n}.jsonl") for n in ("base","B2_20","B2_50")}
    prefix="final_" if finalized else ""
    replacements={}
    if finalized:
        final=read("network_done.json")
        assert final["predictions"]==fh(P/"complete.jsonl") and final["unresolved"]==0
        preds=records(P/"complete.jsonl")
        for item in read("lineage.json")["patch"]:
            i=item["i"]
            routes[i]=item["route"]
            fixed["B2_20"][i]["s"]["B2_20"]=item["short"]["ids"]
            fixed["B2_50"][i]["s"].update(B2_50=item["first"],B2_50S=preds[i]["p"]["K"]["strict"])
        updates=read("reretrieval.json")
        for key,val in updates["pools"].items():
            i=int(key)
            pools[i].update(val)
            fixed["base"][i]["s"]=val["s"]
            extra[i]["ids"]=val["extra"]
            extra[i]["added"]=len(val["extra"])-len(val["c"]["50"])
        for f in sorted((P/"recovery").glob("*.json")):
            z=json.loads(f.read_bytes())
            if z["status"]=="ok":
                tag=z["slot"][:-1]
                a=(z["i"],tag[-1])
                if a not in replacements or tag.startswith("new"):
                    replacements[a]=f
    score=read(prefix+"quality.json")
    effects=read(prefix+"effects.json")["contrasts"]
    analysis=read(prefix+"mechanism.json")
    lock=read("pred_lock.json")
    assert score["manifest"]==fh(P/("network_done.json" if finalized else "pred_lock.json"))
    assert lock["frozen"]==fh(P/"predictions.jsonl")
    for n,h in lock["script"].items():
        assert fh(P/n)==h
    freq=Counter()
    checked=0
    rows=[]
    angles="KDT"+("H" if lock["high"] else "")
    mnames=angles+"QE"
    sets={k:[] for k in mnames}
    for i,(p,initial,move,a) in enumerate(zip(preds,pools,extra,routes,strict=True)):
        assert i==p["i"]==initial["i"]==move["i"]==a["i"] and p["choices"]==a
        assert p["p"]["K"]["ids"]==fixed["B2_50"][i]["s"]["B2_50"]
        assert p["p"]["K"]["strict"]==fixed["B2_50"][i]["s"]["B2_50S"]
        for s in "QE":
            assert p["p"][s]==p["p"][a[s]]
        freq[a["Q"]+a["E"]]+=1
        opts=initial["c"]
        c={"K":set(opts["50"]),"H":set(opts["50"]),"D":set(opts["200"]),
           "T":set(opts["50"])|set(move["ids"])}
        for s in mnames:
            cand=c[a[s]] if s in "QE" else c[s]
            sets[s].append(cand)
            r=p["p"][s]
            assert len(set(r["ids"]))==len(r["ids"])<=10 and set(r["ids"])<=cand
            if r["flag"]=="fallback":
                assert r["ids"]==initial["s"]["F"]
            if r["flag"]!="ok":
                assert r["strict"]==initial["s"]["F"]
        # End-to-end receipt check independent of the prediction parser.
        for s in angles:
            if s=="K":
                standard=A/"calls"/f"B2_50_{i}.json"
                if not standard.exists():
                    standard=P.parent/"depth_agent_20261213"/"receipts"/f"k50_{i}.json"
            else:
                standard=P/"calls"/f"{s}_{i}.json"
            name=replacements.get((i,s),standard)
            if not name.exists():
                old="K" if c["K"]==c[s] else "T"
                assert s=="T" and old=="K" or s=="D" and c[old]==c[s]
                assert p["p"][s]==p["p"][old]
                continue
            rec=json.loads(name.read_bytes())
            assert rec["i"]==i
            size=min(10,len(c[s]))
            order=sorted(c[s],key=lambda d:hashlib.sha256(f"depth:20261213:{i}:{d}".encode()).digest())
            f=initial["s"]["F"]
            valid=False
            if rec["status"]=="ok":
                try:
                    raw=json.loads(rec["raw"])["top"]
                    valid=isinstance(raw,list) and len(raw)==size and all(type(k) is int for k in raw)
                except (TypeError,KeyError,ValueError):
                    pass
            if valid:
                seq=[]
                for num in raw:
                    if 101<=num<101+len(order) and order[num-101] not in seq:
                        seq.append(order[num-101])
                flag="ok" if len(seq)==size else "repair"
                for d in f+order:
                    if len(seq)>=size:
                        break
                    if d not in seq:
                        seq.append(d)
            else:
                flag="fallback"
                seq=f
            assert seq==p["p"][s]["ids"] and flag==p["p"][s]["flag"]
        pos=[[v["ids"].index(d)+1 if d in v["ids"] else 0 for d in labels[i]]
             for v in (p["p"][s] for s in angles)]
        flags=[p["p"][s]["flag"][0] for s in angles]
        rows.append([i,len(labels[i]),a["Q"]+a["E"],move["added"],"".join(flags),pos])
    assert freq==analysis["decisions"] and len(rows)==1543
    for s in mnames:
        x=analysis["bounds"][s]
        matched=[len(sets[s][i].intersection(labels[i])) for i in ids]
        assert x["links"]==sum(matched) and x["zero"]==matched.count(0)
        near(x["coverage"],sum(matched[i]/len(labels[i]) for i in ids)/1543)
    def ranking(i,s,strict=False):
        if s in "ORF":
            return fixed["base"][i]["s"][s]
        if s=="M":
            return fixed["B2_20"][i]["s"]["B2_20"]
        return preds[i]["p"][s]["strict" if strict else "ids"]
    for target in ("metrics","strict"):
        for s,table in score[target].items():
            for k,out in table.items():
                k=int(k)
                c=Counter()
                for i,y in labels.items():
                    seq=ranking(i,s,target=="strict")[:k]
                    pos=sorted(seq.index(d)+1 for d in y if d in seq)
                    count=len(pos)
                    c["links"]+=count
                    c["hit"]+=int(count>0)
                    c["full"]+=int(count==len(y))
                    c["recall"]+=count/len(y)/1543
                    c["mrr"]+=(1/pos[0] if count else 0)/1543
                    c["ndcg"]+=sum(1/math.log(v+1) for v in pos)/sum(1/math.log(v+2) for v in range(min(k,len(y))))/1543
                assert out["n"]==1543
                for metric,val in c.items():
                    near(out[metric],val)
                checked+=1
    business={}
    for k in (5,10):
        action_scores={s:[set(ranking(i,s)[:k])&set(labels[i]) for i in ids] for s in mnames}
        for pair,obj in effects.items():
            left,right=pair
            check=Counter()
            for i in ids:
                u,v=action_scores[left][i],action_scores[right][i]
                check["win" if len(u)>len(v) else "tie" if len(u)==len(v) else "loss"]+=1
                check["plus"]+=len(u-v)
                check["minus"]+=len(v-u)
                check["rescue"]+=bool(u) and not v
                check["lost"]+=bool(v) and not u
                check["fullup"]+=len(u)==len(labels[i]) and len(v)!=len(labels[i])
                check["fulldown"]+=len(v)==len(labels[i]) and len(u)!=len(labels[i])
            exp=obj[str(k)]
            assert check==exp["pairs"]
            near(exp["delta"],score["metrics"][left][str(k)]["recall"]-score["metrics"][right][str(k)]["recall"])
        t=Counter()
        gain=Counter()
        for i,r in enumerate(rows):
            key=r[2]
            act={s:len(action_scores[s][i]) for s in mnames}
            delta=act["E"]-act["Q"]
            t[key+("+" if delta>0 else "-" if delta<0 else "=")]+=1
            gain[key]+=delta/len(labels[i])/1543
        business[k]=dict(cross=t,contribution=gain)
        near(sum(gain.values()),effects["EQ"][str(k)]["delta"])
    initial=read("accounting.json")
    # seal.py stores this amount rounded to seven decimal places.
    amount=initial["carry"]+sum(initial["estimated"].values())+sum(initial["reserved"].values())
    assert initial["ledger"]==round(amount,7)
    assert initial["ledger"]<=90 and initial["request_count"]==len(list((P/"calls").glob("*.sent")))
    part=json.dumps(dict(rows=rows,order=angles),separators=(",",":")).encode()
    compressed=P/(prefix+"review.json.gz")
    with compressed.open("xb") as x:
        x.write(gzip.compress(part,mtime=0))
    compressed.chmod(0o400)
    doc=dict(checked=datetime.now().astimezone().isoformat(),questions=len(rows),links=sum(map(len,labels.values())),
           results=checked,comparisons=2*len(effects),bytes=compressed.stat().st_size,
           raw=fh(compressed),audit=fh(Path(__file__)),transitions=business,ok=True)
    write(prefix+"validation.json",doc)
    print({k:v for k,v in doc.items() if k!="transitions"})

if __name__=="__main__":
    import sys
    main("final" in sys.argv[1:])
