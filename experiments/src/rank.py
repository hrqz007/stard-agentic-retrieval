"""Reproducible corpus-only BM25 index and training query cache. No labels."""
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
import hashlib
import heapq
import json
import math
import re
import time
import unicodedata as ud
import jieba

from partition import ROOT, N_QUERIES
DATA = Path("data")
K1, B = 1.2, 0.75
DEPTH = 200
STOP = set("""的 地 得 了 是 也 有 和 在 从 要 为 于 到 将 与 中 及 或 以及 而 由 把 被 可以 能 是否 应该
自己 请问 可以 吗 呢 怎么 如何 哪些 什么 这个 那个 如果 这样 这种 就 会 对 我 你 他 她 他们 我们 我们家 当 其 一个
之后 后 前 现 现在 时 这 那 该 我想 请 一下 想 知道 请教 问 问题 行为 情况 下 需要 应 能否 是否是
为什么 应当 那么 什么样 是否可以 还有 昨天 您好 谢谢""".split())
tok = jieba.Tokenizer()
tok.tmp_dir = str(ROOT.resolve())
tok.cache_file = "jieba-0.42.1.cache"
jieba.setLogLevel(40)

def normalize(text):
    return ud.normalize("NFKC",text.replace("\\n","\n")).lower()

@lru_cache(maxsize=500)
def words(text):
    return tuple((w,l,r) for w,l,r in tok.tokenize(text,HMM=False)
                 if w not in STOP and re.search("[一-鿿a-z0-9]",w))

def spans(query):
    # Query is already NFKC-normalized. Offsets refer to that exact string.
    ts = [(w,l,r) for w,l,r in words(query) if len(w)>=2 or re.search("[0-9]",w)]
    result = {}
    for i,(w,l,r) in enumerate(ts):
        result.setdefault(w,(l,r))
        if i and ts[i-1][2]==l:
            left = ts[i-1][1]
            result.setdefault(query[left:r],(left,r))
    assert all(query[l:r]==w for w,(l,r) in result.items())
    return result

def qdata():
    rows = []
    for line in (ROOT/"queries.jsonl").read_text().splitlines():
        row = json.loads(line)
        cloud = json.loads((ROOT/"cloud"/f"q{row['id']}.json").read_text())
        assert row["id"]==cloud["id"]
        q,r = (normalize(s) for s in (row["q"],cloud["r"]))
        rows.append((row["id"],q,r,spans(q)))
    assert len(rows)==N_QUERIES
    return rows

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

class Corpus:
    def __init__(self,queries):
        file = DATA/"corpus.jsonl"
        assert digest(file)=="15c77a1333d947ec88cf4cb4c99d70dafd946ec91d35f2bbc77824817c7f7fa4"
        terms = {w for _,q,r,cues in queries for s in (q,r,*cues) for w,_,_ in words(s)}
        self.body = {}
        self.post = defaultdict(list)
        lengths = {}
        with file.open() as f:
            for line in f:
                x = json.loads(line)
                d = x["id"]
                assert d not in lengths
                body = normalize(x["content"])
                self.body[d] = body
                ts = words(normalize(x["name"])+"\n"+body)
                lengths[d] = len(ts)
                for w,n in Counter(w for w,_,_ in ts if w in terms).items():
                    self.post[w].append((d,n))
        self.n = len(lengths)
        assert self.n==55348
        avg = sum(lengths.values())/self.n
        scale = {d:K1*(1-B+B*dl/avg) for d,dl in lengths.items()}
        for w,entries in self.post.items():
            weight = self.idf(len(entries))*(1+K1)
            self.post[w] = [(d,weight*tf/(tf+scale[d])) for d,tf in entries]
        print("index",self.n,len(self.post),"avgdl",round(avg,3),flush=True)

    def idf(self,df):
        return math.log((self.n+1)/(df+0.5))

    @lru_cache(maxsize=10000)
    def cue_idf(self,span):
        return self.idf(sum(span in b for b in self.body.values()))

    def rank(self,s):
        # Distinct query terms, document tf and length normalization as in BM25.
        score = defaultdict(float)
        for w in sorted(set(w for w,_,_ in words(s))):
            for d,contribution in self.post.get(w,()):
                score[d] += contribution
        ids = heapq.nsmallest(DEPTH,score,key=lambda d:(-score[d],d))
        return [[d,score[d]] for d in ids]

def ids(ranking):
    return [d for d,_ in ranking]

def fusion(left,right,c,L,w=1.0):
    scores = defaultdict(float)
    for lst,wt in ((left,w),(right,1.0)):
        for i,d in enumerate(lst[:L],1):
            scores[d] += wt/(c+i)
    return sorted(scores,key=lambda d:(-scores[d],d))[:10],scores

def build():
    rows = qdata()
    start = time.monotonic()
    db = Corpus(rows)
    print("built seconds",round(time.monotonic()-start,2),flush=True)
    cache = ROOT/"initial.jsonl"
    with cache.with_suffix(".tmp").open("w") as out:
        for i,(qid,q,r,cues) in enumerate(rows,1):
            query = dict(id=qid)
            for name,s in (("q",q),("r",r),("qr",q+" "+r)):
                t = time.monotonic()
                query[name] = db.rank(s)
                query[name+"_ms"] = (time.monotonic()-t)*1000
            query["cues"] = [[w,l,h,db.cue_idf(w)] for w,(l,h) in cues.items()]
            out.write(json.dumps(query,ensure_ascii=False)+"\n")
            if i%25==0:
                print(i,"of",len(rows),round(time.monotonic()-start,2),flush=True)
    cache.with_suffix(".tmp").replace(cache)
    print("ranked",digest(cache))

if __name__=="__main__":
    build()
