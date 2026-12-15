"""Derive disjoint single- and multi-ID train sets. No inference or rescoring."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import json

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent / "data"
COMMIT = "bae10e1f358685446c3af4b15e7b94724f83bc9e"
INPUTS = {
    "train.query.txt": "78584b536fcd975dd23827cf0b9b81dbadba08cfb20244fd369adb7b540a987c",
    "qrels.train.tsv": "f8fe6531287326d06ef541a0e02f16fd59ccf324ce736537aeb9b5208c8a9fc9",
    "corpus.jsonl": "15c77a1333d947ec88cf4cb4c99d70dafd946ec91d35f2bbc77824817c7f7fa4",
}

def digest(b):
    return sha256(b).hexdigest()

def stream(name):
    raw = (SOURCE / name).read_bytes()
    if digest(raw) != INPUTS[name]:
        raise ValueError("Unpinned input: " + name)
    yield from raw.decode("utf-8-sig").splitlines()

def encode(o):
    return (json.dumps(o, ensure_ascii=False, separators=(",", ":"))+"\n").encode()

def build():
    questions = {}
    for line in stream("train.query.txt"):
        number, question = line.split("\t", 1)
        questions[int(number)] = question
    answers = defaultdict(list)
    for line in stream("qrels.train.tsv"):
        q, _, d, rel = line.split()
        if int(rel)>0 and int(d) not in answers[int(q)]:
            answers[int(q)].append(int(d))
    assert questions.keys() == answers.keys()
    keys = {d for group in answers.values() for d in group}
    docs = {}
    for line in stream("corpus.jsonl"):
        doc = json.loads(line)
        if doc["id"] in keys:
            docs[doc["id"]] = doc
    assert set(docs) == keys
    payload = {"LICENSE": (SOURCE/"LICENSE").read_bytes()}
    stats = {}
    # Each gold set retains the original reference order; order is not a rank.
    for tag, single in (("single",True), ("multiple",False)):
        ids = sorted(i for i in questions if (len(answers[i])==1) == single)
        payload[tag+"/questions.jsonl"] = b"".join(encode(dict(qid=i, question=questions[i])) for i in ids)
        payload[tag+"/gold.jsonl"] = b"".join(encode(dict(qid=i, doc_ids=answers[i])) for i in ids)
        stats[tag] = dict(queries=len(ids), links=sum(len(answers[i]) for i in ids))
    payload["reference/articles.jsonl"] = b"".join(encode(docs[d]) for d in sorted(docs))
    payload["README.txt"] = f"""STARD 法条检索参考答案 | train | v1 | 2026-12-13
原始数据：https://github.com/oneal2000/STARD/tree/{COMMIT}
引文：Su et al. (2024), STARD, Findings of EMNLP, https://aclanthology.org/2024.findings-emnlp.625/
来源：data/example/train.query.txt、data/example/qrels.train.tsv、data/corpus.jsonl。原许可见 LICENSE。

single：一个题号只对应一个不同的正标注法条 ID，{stats['single']['queries']} 题。用于单目标检索。
multiple：同一题号对应多个正标注 ID，{stats['multiple']['queries']} 题。保留完整集合，不挑一条代替其他条文。
每组 questions.jsonl 只有题号和原题，gold.jsonl 只有题号和原标注编号列表。按 qid 关联。
doc_ids 不表示相关度排序。单一标注不表示现实中只有一种法律结论。未增加、删除或改写原标注。
reference/articles.jsonl 是编号、名称和正文对照表，仅供核对，不能作为检索库。
检索时务必使用原始 55,348 条完整法条库，不向检索器或模型提供 gold、分组标签或参考表。
评测前先保存预测，再按题号匹配答案。没有运行模型，没有使用 dev 答案。
""".encode("utf-8")
    manifest = dict(revision=COMMIT, split="train", inputs=INPUTS, groups=stats, queries=len(questions),
                    links=sum(map(len,answers.values())), files={f:digest(b) for f,b in payload.items()})
    payload["manifest.json"] = encode(manifest)
    for name,b in payload.items():
        p = ROOT/"release"/name
        p.parent.mkdir(exist_ok=True,parents=True)
        with p.open("xb") as h:
            h.write(b)
    archive = ROOT/"stard_train_gold_v1.zip"
    with ZipFile(archive,"x",compression=ZIP_DEFLATED,compresslevel=9) as z:
        for f,b in payload.items():
            z.writestr(f,b)
    with ZipFile(archive) as z:
        assert z.testzip() is None
        assert all(z.read(f)==b for f,b in payload.items())
        got, pairs = {}, []
        for tag in stats:
            query_rows = list(map(json.loads,z.read(tag+"/questions.jsonl").splitlines()))
            gold_rows = list(map(json.loads,z.read(tag+"/gold.jsonl").splitlines()))
            for q,g in zip(query_rows,gold_rows,strict=True):
                i=q["qid"]
                assert i==g["qid"] and i not in got and set(q)=={"qid","question"}
                assert (len(g["doc_ids"])==1)==(tag=="single")
                got[i]=q["question"]
                pairs.extend((i,d) for d in g["doc_ids"])
        original=[(int(a),int(d)) for a,_,d,y in (s.split() for s in stream("qrels.train.tsv")) if int(y)>0]
        assert got==questions and sorted(pairs)==sorted(original)
    print(json.dumps(dict(groups=stats, n=len(got), links=len(pairs), size=archive.stat().st_size,
                          sha256=digest(archive.read_bytes()), verified=True)))

if __name__=="__main__":
    build()
