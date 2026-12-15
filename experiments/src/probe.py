"""Freeze every pairing before executing the feedback probes; no qrels."""
from collections import Counter
import json
import time
from rank import ROOT,Corpus,ids,fusion,qdata,digest,words

from partition import N_QUERIES
CONFIG = [(60,100),(60,50),(60,200),(20,100)]

def propose(db,row,q,r,c,L):
    left,right = ids(row["q"]),ids(row["r"])
    O,R = left[:10],right[:10]
    F,raw = fusion(left,right,c,L)
    weight = {s:w for s,_,_,w in row["cues"]}
    offsets = {s:i for s,i,_,_ in row["cues"]}
    total = sum(weight.values())
    mask = {d:{s for s in weight if s in db.body[d]} for d in set(O+F)}
    cover = Counter(s for d in F for s in mask[d])
    dropped = {s for s in weight if s not in r}
    singles = {w for w,_,_ in words(q)}
    anchors = sorted(singles & weight.keys(),key=lambda s:(-weight[s],offsets[s]))[:3]
    guard = O if dropped.intersection(anchors) else F
    D = {u:sorted((mask[u] & dropped) - cover.keys()) for u in O if u not in F}
    D = {u:ss for u,ss in D.items() if ss}
    base = dict(id=row["id"],c=c,L=L,O=O,R=R,F=F,concat=ids(row["qr"])[:10],
                weighted=fusion(left,right,c,L,2.0)[0],guard=guard,
                D=list(D),lost_word=bool(dropped),a=False,pair=None)
    options = []
    for u,ss in D.items():
        gain = sum(weight[x] for x in sorted(mask[u]-cover.keys()))
        for v in F:
            loss = sum(weight[x] for x in sorted(mask[v]-mask[u]) if cover[x]==1)
            delta = (gain-loss)/total
            score = delta+(c+1)/2*(raw[u]-raw[v])
            for s in ss:
                key = (-score,-weight[s],O.index(u),-F.index(v),offsets[s],u,v,s)
                pair = dict(u=u,v=v,s=s,B=score,coverage=delta,source=[offsets[s],offsets[s]+len(s)])
                options.append((key,pair))
    if options:
        pair = min(options,key=lambda item:item[0])[1]
        base.update(pair=pair,a=pair["B"]>0)
    return base

def transact(plan,row,db,probes,original,rewrites):
    pair = plan["pair"]
    out = dict(id=plan["id"],c=plan["c"],L=plan["L"],P=None,gate=False)
    if pair:
        u,v,s = pair["u"],pair["v"],pair["s"]
        l,h = pair["source"]
        assert original[plan["id"]][l:h]==s and s not in rewrites[plan["id"]]
        assert u in set(plan["O"])-set(plan["F"]) and v in plan["F"]
        assert s in db.body[u] and all(s not in db.body[d] for d in plan["F"])
        key = (plan["id"],s)
        if key not in probes:
            start = time.monotonic()
            ranks = db.rank(rewrites[plan["id"]]+" "+s)
            probes[key] = dict(id=plan["id"],s=s,rank=ranks,ms=(time.monotonic()-start)*1000)
        replay = ids(probes[key]["rank"])
        P,_ = fusion(ids(row["q"]),replay,plan["c"],plan["L"])
        right = ids(row["r"])
        out.update(P=P,gate=u in P and v not in P,
                   r_u=right.index(u)+1 if u in right else None,
                   rp_u=replay.index(u)+1 if u in replay else None,
                   r_v=right.index(v)+1 if v in right else None,
                   rp_v=replay.index(v)+1 if v in replay else None)
    return out

def lock(name,rows):
    path = ROOT/name
    payload = "".join(json.dumps(d,sort_keys=True,ensure_ascii=False)+"\n" for d in rows)
    if path.exists():
        assert path.read_text()==payload, f"Locked: {path}"
    else:
        with path.open("x") as f:
            f.write(payload)
    return digest(path)

if __name__=="__main__":
    queries = qdata()
    next_q = {qid:q for qid,q,r,s in queries}
    rewrites = {qid:r for qid,q,r,s in queries}
    cache = {r["id"]:r for r in map(json.loads,(ROOT/"initial.jsonl").read_text().splitlines())}
    assert len(cache)==N_QUERIES and set(cache)==set(next_q)
    db = Corpus(queries)
    plans = [propose(db,r,next_q[r["id"]],rewrites[r["id"]],c,L) for c,L in CONFIG for r in cache.values()]
    print("locked",lock("proposals.jsonl",plans),flush=True)
    print("counts",[(c,L,sum(bool(p["pair"]) for p in plans if (p["c"],p["L"])==(c,L))) for c,L in CONFIG],flush=True)
    feedback = {}
    results = [transact(p,cache[p["id"]],db,feedback,next_q,rewrites) for p in plans]
    print("results",lock("actions.jsonl",results),flush=True)
    print("distinct diagnostic probes",len(feedback))
    with (ROOT/"probes.jsonl").open("w") as f:
        for d in feedback.values():
            f.write(json.dumps(d,ensure_ascii=False)+"\n")
