"""One query per row, all original positive statute IDs. Never read dev."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo
import json
import sys

HERE = Path(__file__).resolve().parent
PIN = "211278827c5476252274df8563bc0795649085278d7ae4147106bccc8cd895e4"

def digest(b):
    return sha256(b).hexdigest()

def encode(v):
    return (json.dumps(v, ensure_ascii=False, separators=(",", ":")) + "\n").encode()

def verify_original(folder, metadata, questions, answers):
    def original(name):
        b=(folder/name).read_bytes()
        assert digest(b)==metadata["inputs"][name]
        return b.decode("utf-8-sig").splitlines()
    source={int(i):q for i,q in (line.split("\t",1) for line in original("train.query.txt"))}
    pairs=Counter((int(q),int(d)) for q,_,d,r in (line.split() for line in original("qrels.train.tsv")) if int(r)>0)
    labeled={q for q,d in pairs}
    assert questions=={i:q for i,q in source.items() if i in labeled}
    assert pairs==Counter((i,d) for i,ds in answers.items() for d in ds)
    return len(source)

def build(source, dest, originals=None):
    b=source.read_bytes()
    assert digest(b)==PIN
    qs, gold={}, {}
    with ZipFile(BytesIO(b)) as z:
        meta=json.loads(z.read("manifest.json"))
        assert z.testzip() is None and meta["split"]=="train"
        assert all(digest(z.read(f))==h for f,h in meta["files"].items())
        def lines(name):
            return map(json.loads,z.read(name).splitlines())
        for tag in ("single","multiple"):
            for q in lines(tag+"/questions.jsonl"):
                assert q["qid"] not in qs
                qs[q["qid"]]=q["question"]
            for a in lines(tag+"/gold.jsonl"):
                assert a["qid"] not in gold
                gold[a["qid"]]=a["doc_ids"]
        files={"LICENSE":z.read("LICENSE"),"reference/articles.jsonl":z.read("reference/articles.jsonl")}
        names={a["id"]:a["name"] for a in lines("reference/articles.jsonl")}
    assert qs.keys()==gold.keys()
    ids=sorted(i for i in qs if gold[i])
    answers={i:gold[i] for i in ids}
    n=meta["queries"]
    if originals is not None:
        n=verify_original(originals,meta,{i:qs[i] for i in ids},answers)
    assert n==meta["queries"]
    stats=dict(source_queries=n,included=len(ids),excluded_no_positive=n-len(ids),
               links=sum(len(v) for v in answers.values()),single=sum(len(v)==1 for v in answers.values()),
               multiple=sum(len(v)>1 for v in answers.values()))
    files["questions.jsonl"]=b"".join(encode(dict(qid=i,question=qs[i])) for i in ids)
    files["gold.jsonl"]=b"".join(encode(dict(qid=i,doc_ids=answers[i])) for i in ids)
    files["reference/answers.txt"]=("STARD 研发集原题与全部标注法条\n\n"+"".join(
        f"题号 {i}    {qs[i]}\n"+"".join(f"    [{d}] {names[d]}\n" for d in answers[i])+"\n" for i in ids)).encode("utf-8-sig")
    files["README.txt"]=f"""STARD 中文法条检索研发集 v2（train，2026-12-13）
入选条件：原作者标注至少一条相关法条。不区分单标注和多标注，不以模型是否命中筛选。
入选 {len(ids)} 题，保留 {stats['links']} 个题目与法条配对，未标注排除 {n-len(ids)} 题。
questions.jsonl：题号 qid、原题 question。仅将问题作为检索输入。
gold.jsonl：以 qid 对应全部正标注 doc_ids。每个题号只出现一次，编号顺序不是相关度排名。
reference/answers.txt：按题查看原题、所有标注法条编号和名称。reference/articles.jsonl：原法条对照。
检索使用原始 55,348 条语料库。不要用对照表作候选库，不向模型提供答案。
先固定预测，后按题号评分；零命中问题仍参与统计。未读取 dev 标注。
来源：https://github.com/oneal2000/STARD/tree/{meta['revision']}
Su et al. (2024), STARD, Findings of EMNLP. https://aclanthology.org/2024.findings-emnlp.625/
""".encode("utf-8-sig")
    files["manifest.json"]=encode(dict(split="train",revision=meta["revision"],inputs=meta["inputs"],
        rule="at least one original positive doc_id",stats=stats,files={s:digest(a) for s,a in files.items()}))
    buffer=BytesIO()
    with ZipFile(buffer,"w") as z:
        for path,raw in files.items():
            entry=ZipInfo(path,(2026,12,13,0,0,0))
            entry.create_system=3
            z.writestr(entry,raw)
    with dest.open("xb") as f:
        f.write(buffer.getvalue())
    with ZipFile(dest) as z:
        assert z.testzip() is None and all(z.read(k)==v for k,v in files.items())
        question_rows=list(map(json.loads,z.read("questions.jsonl").splitlines()))
        answer_rows=list(map(json.loads,z.read("gold.jsonl").splitlines()))
        assert len(question_rows)==len(answer_rows)==len(ids)
        for i,q,g in zip(ids,question_rows,answer_rows,strict=True):
            assert q==dict(qid=i, question=qs[i]) and g==dict(qid=i,doc_ids=gold[i]) and g["doc_ids"]
    if originals is not None:
        for name,raw in files.items():
            p=HERE/"release"/name
            p.parent.mkdir(parents=True,exist_ok=True)
            with p.open("xb") as f:
                f.write(raw)
    print(json.dumps(dict(**stats,bytes=dest.stat().st_size,sha256=digest(dest.read_bytes()),verified=True)))

if __name__=="__main__":
    if len(sys.argv)==3:
        build(Path(sys.argv[1]), Path(sys.argv[2]))
    else:
        build(HERE.parent/"gold_train_v1_20261213"/"stard_train_gold_v1.zip",
              HERE/"stard_train_gold_v2.zip", HERE.parent/"data")
