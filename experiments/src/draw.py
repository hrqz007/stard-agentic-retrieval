"""Sample only training queries. Keep label information out of the rewrite file."""
from collections import defaultdict, Counter
from pathlib import Path
import hashlib
import json
import random
import re
import unicodedata

SEED = 20261213
N = 100
from partition import ROOT as out, N_QUERIES
out.mkdir(parents=True, exist_ok=True)
raw = Path("data/train.query.txt").read_text(encoding="utf-8-sig").splitlines()
queries = {int(q): s for q,s in (line.split("\t") for line in raw)}
gold = defaultdict(set)
labels = Path("data/qrels.train.tsv").read_text(encoding="utf-8-sig").splitlines()
for row in labels:
    q, _, d, rel = row.split()
    assert rel == "1"
    gold[int(q)].add(int(d))
assert set(queries)==set(gold) and len(raw)==len(queries)==len(set(queries.values()))
assert sum(map(len,gold.values()))==len(labels)
single = sorted(q for q in queries if len(gold[q]) == 1)
multi = sorted(set(queries)-set(single))
n1 = round(N*len(single)/len(queries))
rng = random.Random(SEED)
ids = rng.sample(single,n1) + rng.sample(multi,N-n1)
rng.shuffle(ids)
if N_QUERIES != N:
    claimed = {json.loads(s)["id"] for s in Path("runs/pilot100/queries.jsonl").read_text().splitlines()}
    assert claimed == set(ids) and len(queries)==N_QUERIES+N
    ids = sorted(set(queries)-claimed)
    rng.shuffle(ids)
    N,n1 = len(ids),len(single)-n1
assert N==N_QUERIES

# Normalize identically before sending and before both retrieval paths.
redact = re.compile(r"https?://\S+|[\w.+-]+@[\w.-]+|(?<!\d)\d{7,}[Xx]?|(?:电话|手机号|微信号|QQ号|身份证号|姓名)[：:是为 ]+[\w-]+")
watch = re.compile(r"姓名|我叫|我名叫|身份证号|微信号|邮箱|路\d+号|手机号码|联系电话|QQ号|家庭住址|[\d -]{8,}")
records = []
flagged = []
for q in ids:
    text = unicodedata.normalize("NFKC",queries[q]).strip()
    # Reviewed false positive: this question describes a role, not a person's name.
    clean = text if q==104 and "姓名为公司的法定代表人" in text else redact.sub("某信息",text)
    if watch.search(clean):
        flagged.append(q)
    assert len(clean) <= 200 and clean
    records.append(dict(id=q, q=clean, masked=clean!=text, blocked=q in flagged))
buf = "".join(json.dumps(r,ensure_ascii=False)+"\n" for r in records)
profile = dict(n_train=len(queries),n_qrels=len(labels), single=len(single),multi=len(multi),
               hist=dict(Counter(len(s) for s in gold.values())),seed=SEED,n=N,sample_single=n1,
               sample_multi=N-n1,sample_labels=sum(len(gold[q]) for q in ids),
               masked=sum(r["masked"] for r in records),blocked=flagged,
               sha256=hashlib.sha256(buf.encode()).hexdigest())
for name, body in [("queries.jsonl",buf),("sample.json",json.dumps(profile,indent=2))]:
    p = out/name
    if p.exists():
        assert p.read_text()==body
    else:
        p.write_text(body)
print(profile)
