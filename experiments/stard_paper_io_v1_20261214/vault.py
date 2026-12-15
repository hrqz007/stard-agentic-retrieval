"""Private side. Hash-pinned, label-free sources and no-overwrite checkpoints."""
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import sys
import tempfile

from schema import FROZEN, N, VERSION, baselines, load, pack, require, sha

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
LOCK = BASE/"stard_e18pf_frozen_v1_20261214"
FOLDER = "stard_e18af_15_20261214"
DUAL = "stard_failure_1543_20261214"
FUSED = "stard_fusion_1543_20261214"
SOURCE = "stard_all_gold_v3_20261213/inference_input.jsonl"
RUNS = ROOT/"private"
PROGRAM = ("schema.py","vault.py","record.py","export.py","metrics.py","reference.py",
           "replay.py","PUBLIC.md","boot_groups.py")
MODEL = "deepseek-flash"


def commit(path, data):
    """Publish a complete file atomically, never replace an existing record."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    raw = pack(data)
    fd, name = tempfile.mkstemp(dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd,"wb") as fp:
            fp.write(raw)
            fp.flush()
            os.fsync(fp.fileno())
        tmp.chmod(0o400)
        try:
            os.link(tmp,path)
        except FileExistsError:
            require(path.read_bytes()==raw, "immutable record differs")
    finally:
        tmp.unlink(missing_ok=True)


def sources():
    require(sha(LOCK/"FINAL.sha256")==FROZEN, "unknown freeze")
    entries={name:h for h,name in (s.split(maxsplit=1) for s in (LOCK/"FINAL.sha256").read_text().splitlines())}
    for name in ("frozen.json","paper_budget.json"):
        require(sha(LOCK/name)==entries[name], "invalid chain")
    frozen=load(LOCK/"frozen.json")
    appendix=load(LOCK/"paper_budget.json")
    pins={**frozen["files"],**appendix["archive"]}
    for name in frozen["snapshots"]+appendix["supplementary_snapshots"]:
        require(sha(LOCK/"snapshot"/name)==pins[name]==sha(BASE/name), "source drift: "+name)
    for name in (SOURCE, DUAL+"/prefix.jsonl", FUSED+"/lists.jsonl", FUSED+"/protected.jsonl",
                 "data/corpus.jsonl","stard_autonomous_1543_20261214/bm25.sqlite"):
        require(sha(BASE/name)==pins[name], "data drift: "+name)
    require(sha(ROOT/"boot_groups.py")=="6cc4388a945522a5fe8330a5a7042f8ddfe747488cdf0ad31d0af5e0ead1f19d",
            "bootstrap implementation changed")
    return pins


def indexed(name):
    out={}
    with (BASE/name).open("rb") as fp:
        for raw in fp:
            item=json.loads(raw)
            i=item["i"]
            require(i not in out,"duplicate input")
            out[i]=item
    require(set(out)==set(range(N)),"missing input")
    return out


def initial():
    orig=indexed(DUAL+"/prefix.jsonl")
    lists=indexed(FUSED+"/lists.jsonl")
    seeds=indexed(FUSED+"/protected.jsonl")
    for i in range(N):
        z=lists[i]
        yield i,dict(bm25=orig[i]["a"][:10],e6=z["ids"]["D"],e7=z["ids"]["T"],
                     strict6=z["strict"]["D"],strict7=z["strict"]["T"]),seeds[i]["ids"],z["ids"]["R"]


def algorithms():
    require(__debug__,"optimized mode not supported")
    sys.path.insert(0,str(BASE/FOLDER))
    import agent_af
    return agent_af


def program():
    return {name:sha(ROOT/name) for name in PROGRAM}


class Study:
    """Future entry point. No HTTP client and no default model callback."""
    def __init__(self, path, new=False):
        self.path=Path(path)
        self.pins=sources()
        self.spec=dict(format=VERSION,freeze=FROZEN,questions=N,model=MODEL,thinking="high",
                       program=program(),python=sys.version.split()[0])
        cfg=self.path/"config.json"
        if new:
            self.path.mkdir(mode=0o700,parents=True,exist_ok=False)
            commit(cfg,dict(**self.spec,created=datetime.now(timezone.utc).isoformat()))
        prior=load(cfg)
        prior.pop("created")
        require(prior==self.spec,"run configuration drift")
        self.af=algorithms()
        self.db=self.af.SafeLibrary()
        self.q=self.af.inputs()
        self.seed={}
        for i,item,protected,fused in initial():
            ranks=baselines(item)
            require(ranks["E12P"]==protected and ranks["E12"]==fused,"seed mismatch")
            self.seed[i]=item

    def collect(self,i,transport=None):
        """The injected transport owns spending authorization and network retries."""
        from record import collect
        import fcntl
        require(type(i) is int and i in self.seed,"unknown question")
        with (self.path/"config.json").open("rb") as lock:
            if transport is not None:
                fcntl.flock(lock,fcntl.LOCK_SH)
            require(not (self.path/"seal.json").exists(), "sealed study")
            return collect(self.path,self.af,self.db,i,self.q[i],self.seed[i],transport)
