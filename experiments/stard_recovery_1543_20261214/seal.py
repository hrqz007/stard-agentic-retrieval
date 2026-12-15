"""Joint prediction manifest, label free. This file never invokes a model."""
import launch
from batch import *


def pins():
    launch.check()
    locked()
    assert filehash(P/"launch_lock.json")=="ddb1cae612abc542393ca445315b0642c5046608b29533d5ff90ca53ac477fb6"
    verify_sources()

def raw_sha():
    h=hashlib.sha256()
    for p in sorted(api.CACHE.glob("*.json")):
        h.update((p.name+":"+filehash(p)+"\n").encode())
    return h.hexdigest()

def decode(v,tag,db):
    x=load_call(v,tag,db)
    arr=v["extra"] if tag=="T" else v["c"]["200" if tag=="D" else "50"]
    f=v["s"]["F"]
    ranked,flag,why=prior_decode.parse(x,arr,f)
    strict=ranked if flag=="ok" else f
    return dict(ids=ranked,strict=strict,flag=flag,why=why)

def archive(high):
    pins()
    lock=(P/"guard").open("a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    data=fill(dataset())
    db=old.corpus()
    spent,by,states=ledger()
    assert spent<=CEILING

    fees=Counter()
    unknown=Counter()

    summary={}
    for rec in api.CACHE.glob("*.json"):
        x=json.loads(rec.read_bytes())
        if "finish" not in x:
            unknown[x["slot"]]+=x["charge"]
        else:
            fees[x["slot"]]+=x["charge"]
    assert abs(PREPAID+sum(unknown.values())+sum(fees.values())-spent)<1e-6
    assert (P/"stage_d.json").exists() and (P/"stage_t.json").exists()
    assert (P/"stage_h.json").exists()==high
    src=["lock.json","launch_lock.json","actions.json","supplement.json","routes.jsonl","search.jsonl",
         "stage_t.json","stage_d.json","seal.py","assess.py"]
    if high:
        src.append("stage_h.json")
    planned="TDH" if high else "TD"

    previous={v["i"]:v for v in records(A/"pred_B2_50.jsonl")}

    chosen=Counter()
    expected=set()
    decisions=Counter()
    same=Counter()
    extras=[]
    outputs=[]
    for v,w in zip(data,records(P/"search.jsonl"),strict=True):
        i=v["i"]
        assert w["i"]==i and len(set(w["ids"]))==len(w["ids"])<=20
        assert len(set(v["extra"]))==len(v["extra"]) and set(v["extra"])<=db.keys()
        extras.append(w["added"])
        for s in "QEW":
            x=load_call(v,s,db)
            val,flag=response(x,s)
            expected.add(outfile(s,i).stem)
            if s=="W":
                assert w["terms"]==val.lower()
            else:
                assert v["act"][s]==val and v["act"][s+"_status"]==flag
                chosen[s+"_"+val]+=1
            decisions[s+"_"+flag]+=1
        prev=previous[i]
        preds={"K":dict(ids=v["first"],strict=prev["s"]["B2_50S"],flag=prev["state"],why=prev["reason"])}
        for s in planned:
            alias=reuse(v,s)
            if alias:
                same[s+"_"+alias]+=1
                preds[s]=preds[alias]
            else:
                if s=="H":
                    b2=json.loads(request(v,"H",db))
                    b1=json.loads(prior.body(v,50,"B2",db))
                    assert b2["messages"]==b1["messages"] and b2["reasoning_effort"]=="high"
                    assert b2["thinking"]["type"]=="enabled" and b1["thinking"]["type"]=="disabled"
                preds[s]=decode(v,s,db)
                expected.add(outfile(s,i).stem)
        for s in "QE":
            preds[s]=preds[v["act"][s]]
        for s,pred in preds.items():
            a=v["act"][s] if s in "QE" else s
            pool=v["extra"] if a=="T" else v["c"]["200" if a=="D" else "50"]
            for key in ("ids","strict"):
                seq=pred[key]
                assert len(seq)==len(set(seq))<=10 and set(seq)<=set(pool)
            z=summary.setdefault(s,dict(count=Counter(),reason=Counter()))
            z["count"][pred["flag"]]+=1
            z["reason"][pred["why"]]+=1
        outputs.append(dict(i=i,p=preds,choices=v["act"]))
    actual={p.stem for p in api.CACHE.glob("*.json")}
    assert expected<=actual and all(k.startswith("H_") for k in actual-expected)
    assert not high or actual==expected
    assert read("actions.json")["counts"]==chosen
    assert N==len(outputs)
    save("accounting.json",dict(when=now(),ceiling=CEILING,carry=PREPAID,ledger=round(spent,7),
         estimated=fees,reserved=unknown,stages=by,request_count=len(actual),
         states={a+"_"+b:v for (a,b),v in states.items()},unscored=len(actual-expected)))
    res=dict(script={n:filehash(P/n) for n in src+["accounting.json"]},n=N,extra=sum(extras),unchanged=sum(not a for a in extras),
        when=now(),states=summary,choices=chosen,decision_status=decisions,identical=same,high=high,
        frozen=save_rows("predictions.jsonl",outputs),receipts=raw_sha())
    save("pred_lock.json",res)
    print(res["when"],filehash(P/"pred_lock.json"),summary,read("accounting.json"))

if __name__=="__main__":
    assert sys.argv[1] in ("full","core")
    archive(sys.argv[1]=="full")
