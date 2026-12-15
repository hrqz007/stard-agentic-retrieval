"""Freeze paired potential outcomes from cached calls. No model or internet."""
from prepare import P,B,D,SEED,K,digest,checked,pack,seal,sha,json,LOCK
from collections import Counter
import math

SPLIT="182d48244c13bf4a2ef14ef08aa90c41d9d7a86a34d59e567502ef05b7a6662a"
SPEC="3f06e35b906515f4f7f97de51b81301df7505ad017e471872a514baeff499045"

def inputs():
    checked(P/"protocol.md",SPEC)
    meta=json.loads(checked(P/"split.json",SPLIT))
    assert digest(P/"prepare.py")==meta["script"]
    rows=list(map(json.loads,checked(P/"features.jsonl",meta["features"]).splitlines()))
    assert all(set(r)=={"i","pure","shared","context","sizes","rule","group","fold"} for r in rows)
    return rows

def decode(raw,menu,f):
    try:
        top=json.loads(raw)["top"]
    except (ValueError,KeyError,TypeError):
        return f
    if not isinstance(top,list) or len(top)!=min(10,len(menu)) or any(type(x)!=int for x in top):
        return f
    docs=[menu[j-101] for j in top if 101<=j<101+len(menu)]
    return list(dict.fromkeys(docs+f))[:10]

def result(v,k):
    from depth import path
    rec=v["records"][k]
    reply=json.loads(path(k,v["i"]).read_bytes())
    assert reply["status"]=="ok" and reply["model"]=="deepseek-flash"
    menu=v["candidates"][k]
    fixed=decode(reply["raw"],menu,v["rank"][0])
    assert len(fixed)==min(len(menu),10) and set(fixed)<=set(menu)
    if rec["state"]=="ok":
        assert fixed==rec["ds"]
    g=v["gold"]
    h=sorted(g.intersection(fixed))
    ideal=sum(1/math.log2(2+t) for t in range(min(10,len(g))))
    actual=sum(1/math.log2(2+t) for t,d in enumerate(fixed) if d in g)
    p,c,cache,fee=rec["usage"]
    return dict(hit=h,recall=len(h)/len(g),ndcg=actual/ideal,complete=int(len(h)==len(g)),
                original=len(v["hit"][k])/len(g),first=int(fixed[0] in g),invalid=int(rec["state"]!="ok"),
                tokens=p+c,price=fee,ms=rec["ms"],docs=fixed)

def main():
    x=inputs()
    checked(D/"assessment.py","e648751bb23af02e55b03af24bed2c1e2be71910b07e04c331cbdb478b278c5b")
    from assessment import load
    from depth import path
    cases=load()
    assert len(cases)==len(x)==1235
    for k in K:
        meta=json.loads((D/f"step{k}.json").read_bytes())
        assert sha(b"".join(pack(json.loads(path(k,v["i"]).read_bytes())) for v in cases))==meta["raw"]
    obs=[]
    for row,v in zip(x,cases,strict=True):
        assert v["i"]==row["i"] and v["depth"]["Rule"]==row["rule"]
        obs.append(dict(i=v["i"],n=len(v["gold"]),old=K.index(v["depth"]["Agent"]),
                        actions=[result(v,k) for k in K]))
    check=json.loads(checked(D/"explore.json","65e0ae5565a178b5157956a838637e94b4c3e21f2142b3e2ca67ebff3e82080f"))
    for j,k in enumerate(K):
        m=check["partial"][str(k)]["metrics"]
        for tag in ("tokens","complete","recall","ndcg"):
            z=sum(o["actions"][j][tag] for o in obs)/(len(obs) if tag in ("recall","ndcg") else 1)
            assert abs(z-m[tag])<1e-8,(tag,z,m[tag])
    seal(P/"outcomes.jsonl",b"".join(pack(r) for r in obs))
    meta={f:digest(P/f) for f in ["features.jsonl","split.json","prepare.py","replay.py","protocol.md","outcomes.jsonl"]}
    seal(P/"paired.json",pack(meta))
    print("features and outcomes",digest(P/"paired.json"),len(obs),"verified 4 fixed policies")

if __name__=="__main__":
    main()
