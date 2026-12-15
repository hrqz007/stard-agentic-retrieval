"""Build a single canonical file and a human-readable answer key."""
from read_sources import R,B,S,COMMIT,PINS,digest,inputs,compare,Counter,ZipFile,ZIP_DEFLATED,json

def pack(obj):
    return (json.dumps(obj,ensure_ascii=False,separators=(",",":"))+"\n").encode()

def build():
    qs,answers,docs=inputs()
    check=compare(qs,answers,docs) if (S/"queries.json").is_file() else {}
    if check:
        assert check["doc_set_same"]==len(qs),check
    data=[dict(qid=i,question=qs[i],doc_ids=answers[i],doc_names=[docs[d]["name"] for d in answers[i]])
          for i in sorted(qs)]
    # A view with no labels for actual inference. Never use the combined row as a prompt.
    rows=b"".join(pack(r) for r in data)
    blind=b"".join(pack(dict(qid=i,question=qs[i])) for i in sorted(qs))
    view="STARD 中文法条检索实验数据集\n按原题号排列。方括号内为法条 ID，后列原标注法条名称。\n\n"
    for row in data:
        view+="题号 {}    {}\n".format(row["qid"],row["question"])
        for d,n in zip(row["doc_ids"],row["doc_names"],strict=True):
            view+=f"    [{d}] {n}\n"
        view+="\n"
    stats=dict(queries=len(data),unlabeled=sum(not r["doc_ids"] for r in data),
               links=sum(len(r["doc_ids"]) for r in data),distinct_articles=len(docs))
    assert stats==dict(queries=1543,unlabeled=0,links=2717,distinct_articles=1445)
    payload={"dataset.jsonl":rows,"原题与标注答案.txt":view.encode("utf-8-sig"),
             "LICENSE":(B/"data/LICENSE").read_bytes()}
    payload["说明.txt"]=f"""STARD 法条检索实验数据集（全量版，2026-12-13）
本版统一使用 {len(data)} 道有原始正标注的题，不划分训练集、开发集或测试集。
一个题号对应一行。共 {stats['links']} 个题目与法条配对，涉及 {len(docs)} 个不同法条编号。没有空答案。

dataset.jsonl 是唯一的实验数据文件（UTF-8）。原题与标注答案.txt 是同一批题目的阅读版。
qid：原题号。question：原题。doc_ids：原作者标注的全部相关法条 ID。
doc_names：与 doc_ids 一一对应的原语料库名称。顺序不代表相关性高低。
检索只输入 question。先保存预测，再按 qid 与 doc_ids 对照。检索库为原始 55,348 条语料。
本版为全量评测数据，不能表述成未参与开发的独立测试集。未重新标注或判定法律适用性。

来源：https://github.com/oneal2000/STARD/tree/{COMMIT}
Su et al. (2024), STARD, Findings of EMNLP. https://aclanthology.org/2024.findings-emnlp.625/
原作者许可见 LICENSE。manifest.json 记录来源版本和校验值。
""".encode("utf-8-sig")
    manifest=dict(revision=COMMIT,stats=stats,inputs={p.name:h for p,h in PINS.items()},
                  sha256={k:digest(v) for k,v in payload.items()},cross_check=check)
    payload["manifest.json"]=pack(manifest)
    release=R/"release"
    release.mkdir(exist_ok=True)
    for name,content in payload.items():
        with (release/name).open("xb") as f:
            f.write(content)
    with (R/"inference_input.jsonl").open("xb") as f:
        f.write(blind)
    archive=R/"stard_1543.zip"
    with ZipFile(archive,"x",compression=ZIP_DEFLATED,compresslevel=9) as z:
        for name,content in payload.items():
            z.writestr(name,content)
    with ZipFile(archive) as z:
        assert z.testzip() is None and all(z.read(k)==b for k,b in payload.items())
        saved=list(map(json.loads,z.read("dataset.jsonl").splitlines()))
        assert [r["qid"] for r in saved]==sorted(qs)
        for r,m in zip(saved,map(json.loads,(R/"inference_input.jsonl").read_bytes().splitlines()),strict=True):
            i=r["qid"]
            assert m=={"qid":i,"question":qs[i]} and r["question"]==qs[i]
            assert r["doc_ids"]==answers[i] and r["doc_names"]==[docs[d]["name"] for d in answers[i]]
        assert Counter((r["qid"],d) for r in saved for d in r["doc_ids"])==Counter((i,d) for i in answers for d in answers[i])
    print(json.dumps(dict(stats=stats,check=check,sha256=digest(archive.read_bytes()),size=archive.stat().st_size,
                          dataset_sha=digest(rows),verified=True)))

if __name__=="__main__":
    build()
