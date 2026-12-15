"""Immutable questions/rankings only. No relevance data or network access."""
from pathlib import Path
import hashlib, sys, json, re, gzip
from collections import Counter, defaultdict

P = Path(__file__).resolve().parent
B = P.parent
V = B/"stard_failure_1543_20261214"
D = B/"depth_agent_20261213"
E = B/"risk_agent_20261213"
DEPTHS = (20,50,100,200,500)
CUTS = (1,3,5,10)
N = 1543

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def pinned():
    pins = {P/"protocol_v11.md":"a2b9dbd104a69c0515445214a707a418feef5eac376ed758bc77999f32486a9b",
        V/"BASELINE.sha256":"e4c88d61b65d2c539af966be9f43265805bcc31765247bf3ff85dd6fd931d6fe",
        D/"frozen.json":"ba0619564e2fbb3f05dcc8e452645d700006e30b9061fcef996322aad5cf2f94",
        E/"evidence.py":"80e51eca18ee35db7799948bb9d2bf3eae7d66c3792b94759d7d65ed6e7b62f4",
        E/"invoke.py":"37c367a2dc83ad770df56b972e5bb950c710d48014c050aa313bb41679cf1779"}
    for p,h in pins.items():
        assert digest(p)==h,p
    keep = {"rank_replay.py","paired.py","prefix.jsonl","tail.jsonl.gz","lock_v1.json","protocol_v1.md"}
    for line in (V/"BASELINE.sha256").read_text().splitlines():
        h,f = line.split()
        if f in keep:
            pins[V/f]=h
            keep.remove(f)
    assert not keep
    frozen = json.loads((D/"frozen.json").read_bytes())
    for k in (20,50):
        for f in ("depth.py",f"rank{k}.jsonl",f"step{k}.json"):
            pins[D/f]=frozen[f]
    for p,h in pins.items():
        assert digest(p)==h,p
    return {str(p.relative_to(B)):h for p,h in pins.items()}

assert __debug__
PINS = pinned()
sys.path[:0] = [str(V),str(D)]
import rank_replay as rr
import depth
from depth import pack,sha,old
from rank_replay import records,now

def save(name,obj):
    buf = pack(obj)
    with (P/name).open("xb") as f:
        f.write(buf)
    (P/name).chmod(0o400)

def read(name):
    return json.loads((P/name).read_bytes())

def lock():
    doc=read("design.json")
    assert doc["files"]==PINS and doc["script"]==digest(P/"prepare.py")
    assert doc["pools"]==digest(P/"pools.jsonl")
    return doc

def fusion(a,b,k):
    score = defaultdict(float)
    for ids in (a,b):
        for r,d in enumerate(ids[:k],1):
            score[d]+=1/(60+r)
    return sorted(score,key=lambda d:(-score[d],d))[:10]

def body(row,k,mode,db):
    assert k in DEPTHS and mode in ("B2","B3")
    ds=row["c"][str(k)]
    spec=depth.make(k,dict(i=row["i"],q=row["q"],candidates={k:ds}),db)
    if mode=="B3":
        assert spec.pop("temperature")==0
        spec.update(thinking={"type":"enabled"},reasoning_effort="high",max_tokens=8192)
    return pack(spec)

def history(k):
    ids=[r["i"] for r in records(D/f"rank{k}.jsonl")]
    assert len(set(ids))==len(ids)==1235
    rec={i:json.loads(depth.path(k,i).read_bytes()) for i in ids}
    h=sha(b"".join(pack(x) for x in rec.values()))
    assert h==json.loads((D/f"step{k}.json").read_bytes())["raw"]
    return rec

def main():
    stamp=now()
    rr.pin()
    items,status=rr.inputs()
    db=old.corpus()
    assert len(db)==55348
    hist={k:history(k) for k in (20,50)}
    watch=re.compile(r"我叫|我名叫|身份证号[是为:]|微信号[是为:]|邮箱[是为:]|路\d+号|手机号码[是为:]|联系电话|QQ号[是为:]|家庭住址|[\d -]{8,}|https?://\S+|[\w.+-]+@[\w.-]+|(?<!\d)\d{7,}[Xx]?")
    seen=set()
    cnt=Counter()
    sizes=defaultdict(list)
    with gzip.open(V/"tail.jsonl.gz","rt") as t,(P/"pools.jsonl").open("xb") as f:
        for r,(i,aa,bb) in zip(records(V/"prefix.jsonl"),map(json.loads,t),strict=True):
            assert i==r["i"] and i not in seen
            seen.add(i)
            a,b=r["a"]+aa[:300],r["b"]+bb[:300]
            assert len(set(a))==len(a) and len(set(b))==len(b)
            assert fusion(a,b,100)==r["f"]
            q=items[i][0]
            row=dict(i=i,q=q,blocked=bool(watch.search(q)),s={"O":a[:10],"R":b[:10],"F":r["f"]},c={})
            cnt["blocked"]+=row["blocked"]
            order=sorted(set(a+b+r["f"]),key=lambda d:sha(f"depth:20261213:{i}:{d}".encode()))
            last=set()
            for k in DEPTHS:
                pool=set(a[:k]+b[:k]+r["f"])
                assert last<=pool and pool and pool<=db.keys()
                last=pool
                ds=[d for d in order if d in pool]
                row["c"][str(k)]=ds
                row["s"][f"F{k}"]=fusion(a,b,k)
                sizes[k].append(len(ds))
                if k in hist and i in hist[k]:
                    x=hist[k][i]
                    assert (x["i"],x["k"],x["status"],x["model"],x["finish"])==(i,k,"ok","deepseek-flash","stop")
                    assert x["payload"]==sha(body(row,k,"B2",db))
                    cnt[f"matched_{k}"]+=1
            f.write(pack(row))
    assert seen==set(items)==set(range(N)) and cnt["matched_20"]==cnt["matched_50"]==1235
    (P/"pools.jsonl").chmod(0o400)
    doc=dict(start=stamp,locked=now(),n=len(seen),files=PINS,script=digest(P/"prepare.py"),
             pools=digest(P/"pools.jsonl"),rewrite=status,checks=cnt,
             sizes={k:[min(v),sum(v)/N,max(v)] for k,v in sizes.items()})
    save("design.json",doc)
    print(stamp,doc["locked"],digest(P/"design.json"),cnt,status,doc["sizes"])

if __name__=="__main__":
    main()
