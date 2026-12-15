import base64, hashlib, json, io
from pathlib import Path
from zipfile import ZipFile

root=Path(__file__).resolve().parent
raw=base64.b64decode(b"".join((root/"archive.b64").read_bytes().split()),validate=True)
assert len(raw)==194486 and hashlib.sha256(raw).hexdigest()=="211278827c5476252274df8563bc0795649085278d7ae4147106bccc8cd895e4"
tables={}
with ZipFile(io.BytesIO(raw)) as z:
    assert z.testzip() is None
    manifest=json.loads(z.read("manifest.json"))
    assert all(hashlib.sha256(z.read(n)).hexdigest()==h for n,h in manifest["files"].items())
    def lines(n):
        return [json.loads(line) for line in z.read(n).splitlines()]
    names={r["id"]:r["name"] for r in lines("reference/articles.jsonl")}
    seen=set()
    for tag in ("single","multiple"):
        values=[]
        for q,g in zip(lines(tag+"/questions.jsonl"),lines(tag+"/gold.jsonl"),strict=True):
            assert q["qid"]==g["qid"] and q["qid"] not in seen
            seen.add(q["qid"])
            ds=g["doc_ids"]
            assert (tag=="single")== (len(ds)==1)
            for d in ds:
                values.append([str(q["qid"]),q["question"],str(d),names[d]])
        assert len(values)==manifest["groups"][tag]["links"]
        assert not any(s.startswith("=") for row in values for s in row)
        tables[tag]=values
    assert len(seen)==1235 and sum(map(len,tables.values()))==2205
out=root.parent/"STARD-train-参考答案-v1.zip"
if not out.exists():
    with out.open("xb") as f: f.write(raw)
assert out.read_bytes()==raw
(root/"rows.json").write_text(json.dumps(tables,ensure_ascii=False),encoding="utf-8")
print("bytes",len(raw),"sha256",hashlib.sha256(out.read_bytes()).hexdigest(),"rows",{k:len(v) for k,v in tables.items()}, "lengths",[max(len(row[i]) for data in tables.values() for row in data) for i in range(4)])
