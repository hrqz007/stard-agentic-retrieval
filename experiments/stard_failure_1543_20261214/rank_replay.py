"""Stage 1A. Replay cached queries only. No API and no loading relevance labels."""
from datetime import datetime
from pathlib import Path
from collections import Counter
import sys, json, hashlib, unicodedata, re, gzip, math

P=Path(__file__).resolve().parent
B=P.parent
V=B/"frozen_dev_ei_20261213"
G=B/"stard_all_gold_v3_20261213"
LOCK="c630477e422821ee9969cf2c9853aad80fa8f65f664435516f5f45e54aa7d98b"

def now():
    return datetime.now().astimezone().isoformat()

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def dump(x):
    return json.dumps(x,ensure_ascii=False,separators=(",",":"))+"\n"

def save(name,x):
    with (P/name).open("x") as f:
        f.write(dump(x))
    (P/name).chmod(0o444)

def records(p):
    with p.open() as f:
        yield from map(json.loads,f)

def pin():
    assert sha(P/"lock_v1.json")==LOCK
    doc=json.loads((P/"lock_v1.json").read_bytes())
    assert sha(P/"protocol_v1.md")==doc["protocol"]
    for path,digest in doc["source"].items():
        if not path.endswith("dataset.jsonl"):
            assert sha(B/path)==digest,path
    receipts={str(p.relative_to(B)):sha(p) for s in ("pilot100","rest1135")
              for p in (B/"runs"/s/"cloud").glob("q*.json")}
    assert hashlib.sha256(json.dumps(receipts,sort_keys=True).encode()).hexdigest()==doc["receipts"]
    return doc

def inputs():
    original={r["qid"]:r["question"] for r in records(G/"inference_input.jsonl")}
    clean=re.compile(r"https?://\S+|[\w.+-]+@[\w.-]+|(?<!\d)\d{7,}[Xx]?|(?:电话|手机号|微信号|QQ号|身份证号|姓名)[：:是为 ]+[\w-]+")
    items={}
    status=Counter()
    for sub in ("pilot100","rest1135"):
        root=B/"runs"/sub
        text={r["id"]:r["q"] for r in records(root/"queries.jsonl")}
        for e in records(root/"initial.jsonl"):
            i=e["id"]
            q=text[i]
            s=unicodedata.normalize("NFKC",original[i]).strip()
            assert q==(s if i==104 and "姓名为公司的法定代表人" in s else clean.sub("某信息",s))
            c=json.loads((root/"cloud"/f"q{i}.json").read_bytes())
            assert i not in items and c["id"]==i
            status[c["status"]]+=1
            items[i]=(q,c["r"],e["q"],e["r"])
    rev={row["i"]:row for row in records(V/"revisions.jsonl")}
    for v in records(V/"pools.jsonl"):
        i=v["i"]
        assert i not in items and v["raw"]["id"]==i and v["q"]==original[i] and v["r"]==rev[i]["r"]
        status[rev[i]["status"]]+=1
        items[i]=(v["q"],v["r"],v["raw"]["q"],v["raw"]["r"])
    assert len(items)==1543 and items.keys()==original.keys()
    return items,status

def run():
    start=now()
    doc=pin()
    sys.path.insert(0,str(B/"src"))
    import rank
    rank.DATA=B/"data"
    rank.tok.tmp_dir=str(P)
    assert rank.DEPTH==200 and rank.jieba.__version__=="0.42.1"
    items,status=inputs()
    questions=[]
    lengths=[[],[]]
    with (P/"prefix.jsonl").open("x") as f:
        for i,(q,r,left,right) in sorted(items.items()):
            for j,arr in enumerate((left,right)):
                lengths[j].append(len(arr))
                assert 0<=len(arr)<=200 and len(set(rank.ids(arr)))==len(arr)
                assert all(math.isfinite(s) and s>0 for d,s in arr)
                assert arr==sorted(arr,key=lambda t:(-t[1],t[0]))
            questions.append((i,rank.normalize(q),rank.normalize(r),{}))
            a,b=rank.ids(left),rank.ids(right)
            f.write(dump(dict(i=i,a=a,b=b,f=rank.fusion(a,b,60,100)[0])))
    (P/"prefix.jsonl").chmod(0o444)
    meta=dict(start=start,locked_at=doc["locked_at"],lock=LOCK,code=sha(P/"rank_replay.py"),
              prefix=sha(P/"prefix.jsonl"),rewrite=status,n=len(items),
              lengths=[dict(min=min(x),max=max(x),short=sum(t<200 for t in x)) for x in lengths])
    save("prefix_receipt.json",meta)
    print("prefix",meta,flush=True)
    # Use precisely the original index and scoring routine, varying only the return depth.
    db=rank.Corpus(questions)
    rank.DEPTH=db.n
    validated=0
    diffs=[]
    with (P/"tail.jsonl.gz").open("xb") as raw,gzip.GzipFile(fileobj=raw,mode="wb",compresslevel=1,mtime=0) as f:
        for j,(i,q,r,_) in enumerate(questions,1):
            pair=[]
            for s,stored in zip((q,r),items[i][2:],strict=True):
                actual=db.rank(s)
                assert all(score>0 for d,score in actual)
                if actual[:200]!=stored:
                    diffs.append([i,len(pair),rank.ids(actual[:200])==rank.ids(stored)])
                else:
                    validated+=1
                pair.append(rank.ids(actual[200:]))
            f.write(dump([i,*pair]).encode())
            if j%400==0: print("checked",j,validated,"mismatch",len(diffs),now(),flush=True)
    (P/"tail.jsonl.gz").chmod(0o444)
    result=dict(completed=now(),checked=validated,discrepancies=diffs,tail=sha(P/"tail.jsonl.gz"),
        prefix_receipt=sha(P/"prefix_receipt.json"),n=db.n)
    save("replay_receipt.json",result)
    print("replay",validated,len(diffs),result["tail"],sha(P/"replay_receipt.json"),now())
    assert validated==2*len(questions) and not diffs

if __name__=="__main__":
    run()
