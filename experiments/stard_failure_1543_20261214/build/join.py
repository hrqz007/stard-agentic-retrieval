"""Verify the Shanghai transfer and join public question text locally for presentation."""
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
import gzip,json,base64,sys,collections

root=Path(__file__).resolve().parent
source=Path(sys.argv[1])
receipt=json.loads((root.parent/"score_receipt.json").read_bytes())
raw=base64.b64decode(b"".join((root/"tables.b64").read_bytes().split()),validate=True)
assert len(raw)==receipt["bytes"] and sha256(raw).hexdigest()==receipt["files"]["tables.json.gz"]
panel=json.loads(gzip.decompress(raw))
assert panel["summary"]==json.loads((root.parent/"summary.json").read_bytes())
with ZipFile(source) as z:
    b=z.read("dataset.jsonl")
    assert sha256(b).hexdigest()=="af6f89cc2cfe4d855aac857ebd4aff3d64fd50f2d26deabd4042c6fb12759ff1"
    qs={r["qid"]:r for r in map(json.loads,b.splitlines())}
bench=panel["summary"]["k"]
out=[]
for i,c,t,hs,need,ranks in panel["cases"]:
    row=qs[i]
    assert [d for d,*_ in ranks]==row["doc_ids"]
    assert all(0<=n<=55348 for r in ranks for n in r[1:])
    for k,h in zip(bench,hs,strict=True):
        assert h==sum(bool((x and x<=k) or (y and y<=k) or f) for d,x,y,f in ranks)
    assert not row["question"].startswith("=")
    out.append(dict(id=i,q=row["question"],group=c,tail=t,h=hs,depth=need,
                    ranks=[[*r,v] for r,v in zip(ranks,row["doc_names"],strict=True)]))
assert {r["id"] for r in out}==qs.keys() and len(out)==1543
(root/"display.json").write_text(json.dumps(out,ensure_ascii=False),encoding="utf-8")
(root/"tables.json.gz").write_bytes(raw)
print(len(out),sum(len(r["ranks"]) for r in out),"records matched",sha256(raw).hexdigest())
for key in ["B","C","to500","to1000","farther","no_term_some","no_term_any"]:
    eligible=[r for r in out if (r["group"]==key or r["tail"]==key) and len(r["ranks"])==1 and len(r["q"])<=45]
    chosen=sorted(eligible,key=lambda x:x["id"])[:2]
    for r in chosen:
        print(key,r["id"],r["q"],r["ranks"])
