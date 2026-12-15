from pathlib import Path
import base64, hashlib, io, json
from zipfile import ZipFile

root=Path(__file__).resolve().parent
archive=base64.b64decode(b"".join((root/"all1543.b64").read_bytes().split()),validate=True)
assert len(archive)==145438 and hashlib.sha256(archive).hexdigest()=="b66be119bae193bc8a133b46ce0ab90cf5a44a142cd06507061f793784ab21f7"
with ZipFile(io.BytesIO(archive)) as z:
    assert z.testzip() is None
    manifest=json.loads(z.read("manifest.json"))
    assert all(hashlib.sha256(z.read(k)).hexdigest()==h for k,h in manifest["sha256"].items())
    data=z.read("dataset.jsonl")
    assert hashlib.sha256(data).hexdigest()=="af6f89cc2cfe4d855aac857ebd4aff3d64fd50f2d26deabd4042c6fb12759ff1"
    records=list(map(json.loads,data.splitlines()))
    assert len(records)==1543
    table={q["qid"]:q for q in records}
    assert len(table)==1543 and list(table)==sorted(table)
    assert all(set(q)=={"qid","question","doc_ids","doc_names"} and q["question"] and
               q["doc_ids"] and len(q["doc_ids"])==len(q["doc_names"])==len(set(q["doc_ids"])) for q in records)
    assert sum(len(r["doc_ids"]) for r in records)==2717
    text=z.read("原题与标注答案.txt").decode("utf-8-sig")
    for r in records:
        body=f"题号 {r['qid']}    {r['question']}\n"+"".join(
            f"    [{d}] {n}\n" for d,n in zip(r["doc_ids"],r["doc_names"],strict=True))
        assert body in text
with ZipFile(root.parent/"STARD-train-全部有标注题及参考答案-v2.zip") as old:
    previous=list(map(json.loads,old.read("questions.jsonl").splitlines()))
    gold=list(map(json.loads,old.read("gold.jsonl").splitlines()))
    assert len(previous)==len(gold)==1235
    for q,g in zip(previous,gold,strict=True):
        i=q["qid"]
        assert i==g["qid"] and q["question"]==table[i]["question"] and g["doc_ids"]==table[i]["doc_ids"]
    newids=table.keys()-{q["qid"] for q in previous}
    assert len(newids)==308 and sum(len(table[i]["doc_ids"]) for i in newids)==512
out=root.parent/"STARD-1543题-统一实验数据集.zip"
if not out.exists():
    with out.open("xb") as f:
        f.write(archive)
assert out.read_bytes()==archive
print("verified_all",len(table),"unchanged",len(previous),"added",len(newids),"zip_sha256",hashlib.sha256(out.read_bytes()).hexdigest())
