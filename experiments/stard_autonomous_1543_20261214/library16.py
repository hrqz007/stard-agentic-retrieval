"""Label-free, open-vocabulary STARD backend for dynamic tool calls."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
from functools import lru_cache
from collections import Counter
import hashlib,json,sqlite3,sys,os,re,unicodedata
P=Path(__file__).resolve().parent
B=P.parent
G=B/"stard_all_gold_v3_20261213"/"inference_input.jsonl"
C=B/"data/corpus.jsonl"
INDEX=P/"bm25.sqlite"
def now():
    return datetime.now(timezone(timedelta(hours=8))).isoformat()
def digest(b):
    return hashlib.sha256(b).hexdigest()
def hashfile(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()
def read(p):
    return json.loads(p.read_bytes())
def rows(p):
    with p.open(encoding="utf8") as f:
        yield from map(json.loads,f)
def pack(x):
    return (json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"))+"\n").encode()
def save(p,x):
    with p.open("xb") as f:
        f.write(pack(x))
        f.flush()
        os.fsync(f.fileno())
    p.chmod(0o400)
    return hashfile(p)
def sample():
    return sorted(range(1543),key=lambda i:digest(f"E16-pilot-20261214:{i}".encode()))[:5]
def inputs():
    assert hashfile(G)=="79142881a0a28522713321342d8df3e109dc942463000fbbd1e87e313a686bcb"
    mask=re.compile(r"https?://\S+|[\w.+-]+@[\w.-]+|(?<!\d)\d{7,}[Xx]?|(?:电话|手机号|微信号|QQ号|身份证号|姓名)[：:是为 ]+[\w-]+")
    items={}
    for r in rows(G):
        assert set(r)=={"qid","question"}
        i=r["qid"]
        q=unicodedata.normalize("NFKC",r["question"]).strip()
        items[i]=q if i==104 and "姓名为公司的法定代表人" in q else mask.sub("某信息",q)
    assert set(items)==set(range(1543))
    return items
assert __debug__ and hashfile(B/"src/rank.py")=="e2c4c76e81b848f10652ad02b6b112c00f5c1ad26b0fca81d16df938150e6656"
assert hashfile(B/"src/partition.py")=="7efd5232298a267c30240afaab264c15df3302966988e0180093fc1678220ed9"
sys.path.insert(0,str(B/"src"))
import rank
rank.tok.tmp_dir=str(P)
rank.DATA=B/"data"
assert rank.jieba.__version__=="0.42.1" and rank.DEPTH==200
def verify_sources():
    assert hashfile(C)=="15c77a1333d947ec88cf4cb4c99d70dafd946ec91d35f2bbc77824817c7f7fa4"
    return {str(k.relative_to(B)):hashfile(k) for k in (G,C,B/"src/rank.py",B/"src/partition.py",P/"library16.py")}
class Library:
    def __init__(self):
        rec=read(P/"index.json")
        assert rec["sources"]==verify_sources() and rec["index"]==hashfile(INDEX)
        self.db=sqlite3.connect(f"file:{INDEX}?mode=ro&immutable=1",uri=True,check_same_thread=False)
        self.post=self
        self.articles={r["id"]:(r["name"],r["content"]) for r in rows(C)}
        assert len(self.articles)==55348
    @lru_cache(maxsize=2000)
    def get(self,term,default=()):
        row=self.db.execute("SELECT postings FROM bm WHERE t=?",(term,)).fetchone()
        return json.loads(row[0]) if row else default
    def search(self,q):
        return rank.Corpus.rank(self,rank.normalize(q))
def build():
    assert not INDEX.exists() and not (P/"index.json").exists()
    pins=verify_sources()
    qs=inputs()
    print(now(),"sample",sample(),flush=True)
    # All indexed words are available even for model-generated searches.
    terms=((d["id"],rank.normalize(d["name"])+"\n"+rank.normalize(d["content"]),"",{}) for d in rows(C))
    db=rank.Corpus(terms)
    con=sqlite3.connect(INDEX)
    with con:
        con.execute("CREATE TABLE bm(t TEXT PRIMARY KEY,postings BLOB NOT NULL) WITHOUT ROWID")
        con.executemany("INSERT INTO bm VALUES (?,?)",((k,pack(v)) for k,v in sorted(db.post.items())))
    assert con.execute("pragma integrity_check").fetchone()[0]=="ok"
    n=con.execute("select count(*) from bm").fetchone()[0]
    con.close()
    INDEX.chmod(0o400)
    save(P/"index.json",dict(at=now(),sources=pins,index=hashfile(INDEX),docs=55348,terms=n))
    srv=Library()
    for q in [qs[i] for i in sample()]+["合同履行期限 违约责任","未成年人 监护","临时生成检索词"]:
        assert srv.search(q)==db.rank(rank.normalize(q))
    print(now(),"index replay OK",n,flush=True)
if __name__=="__main__":
    build()
