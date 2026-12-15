"""Offline audit of original API receipt files, including failed transmissions."""
import csv
from collections import Counter, defaultdict
import gzip
import hashlib
from contextlib import ExitStack
import json
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
STAGES = [
    ("runs", "early", 1235),
    ("risk_agent_20261213", "early", 1421),
    ("depth_agent_20261213", "early", 4940),
    ("complement_ei_20261213", "early", 2211),
    ("joint_agent_ei_20261213", "early", 917),
    ("frozen_dev_ei_20261213", "early", 416),
    ("stard_visible_1543_20261214", "retrieval", 616),
    ("stard_recovery_1543_20261214", "retrieval", 9202),
    ("stard_gap_1543_20261214", "gap", 4190),
    ("stard_fusion_1543_20261214", "fusion", 1521),
    ("stard_fulljudge_1543_20261214", "fusion", 1521),
    ("stard_autonomous_1543_20261214", "pilots", 34),
    ("stard_e16_review10_20261214", "pilots", 59),
    ("stard_e17_paired15_20261214", "pilots", 101),
    ("stard_e18_e12p15_20261214", "pilots", 83),
    ("stard_e18r_rerank15_20261214", "pilots", 15),
    ("stard_e18af_15_20261214", "pilots", 114),
    ("stard_formal_e18prf_1543_20261214", "formal", 15336),
]
EXPECTED = {"ok":43657, "ended_length":23, "RemoteDisconnected":191,
            "http_522":16, "AssertionError":44, "URLError":1}
FORMAL = STAGES[-1][0]
FIELDS = ("path","sha256","bytes","status","model","record_id","slot","time","payload_digest")
def check(ok, message):
    if not ok:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def fields(path, data, obj):
    return [path, sha(data), str(len(data)), obj["status"], str(obj.get("model","")),
            str(obj.get("i",obj.get("id",""))), str(obj.get("slot","")),
            str(obj.get("utc",obj.get("ts",""))), obj.get("payload","")]

def file_id(i, name):
    return f"{i:02d}-{name}.zip"

def receipts():
    matched = set()
    counters = Counter()
    groups = Counter()
    stage_stats = {}
    by_slot = defaultdict(list)
    bundles = set()
    with gzip.open(EVIDENCE/"index.csv.gz","rt",encoding="utf8",newline="") as f:
        index=csv.reader(f)
        check(next(index)==list(FIELDS), "index columns")
        for j,(stage,grp,n) in enumerate(STAGES,1):
            path=EVIDENCE/"attempts"/file_id(j,stage)
            bundles.add(path)
            stats=Counter()
            with zipfile.ZipFile(path) as z:
                controls=set(z.namelist())
                names=sorted(p for p in controls if p.endswith(".json"))
                check(len(names)==n and len(controls)==len(z.namelist())==2*n, "stage size: "+stage)
                for name in names:
                    check(name.startswith(stage+"/") and ".." not in name.split("/"), name)
                    check(z.read(name[:-5]+".sent")==b"", "marker "+name)
                    data=z.read(name)
                    obj=json.loads(data)
                    row=fields(name,data,obj)
                    check(row==next(index), "index mismatch: "+name)
                    check(row[1] not in matched, "duplicate body: "+name)
                    matched.add(row[1])
                    stats[obj["status"]]+=1
                    if stage==FORMAL:
                        slot,trial=obj["slot"].rsplit("-",1)
                        check(name==f"{stage}/billing/{obj['slot']}_{obj['i']}.json",name)
                        check(re.fullmatch("[0-9a-f]{64}",obj["payload"]),name)
                        by_slot[obj["i"],slot].append((int(trial),obj["status"],obj["payload"]))
            counters.update(stats)
            groups[grp]+=sum(stats.values())
            stage_stats[stage]=dict(sorted(stats.items()))
        check(next(index,None) is None,"extra index rows")
    check(set((EVIDENCE/"attempts").glob("*.zip"))==bundles,"extra archive")
    check(counters==EXPECTED and len(matched)==43932,"historical status mismatch")
    formal=link_formal(by_slot)
    return dict(total=len(matched),groups=dict(groups),states=dict(sorted(counters.items())),
                formal=formal,stages=stage_stats)

def link_formal(slots):
    seen=set()
    stats={m:Counter() for m in "PRF"}
    audit=json.loads((ROOT/"experiments"/FORMAL/"audit.json").read_bytes())
    recovered=set()
    with (ROOT/"reproduction/replay/traces.jsonl").open(encoding="utf8") as f:
        for line in f:
            record=json.loads(line)
            i,m=record["qid"],record["method"]
            check((i,m) not in seen,"duplicate trace")
            seen.add((i,m))
            stat=stats[m]
            stat["traces"]+=1
            for stage,rounds,attempts,_ in record["trace"]["calls"]:
                sent=0
                stat["stages"]+=1
                for turn in range(1,rounds+1):
                    key=(i,f"{m}_{stage}_{turn}")
                    hist=sorted(slots.pop(key))
                    check([h[0] for h in hist]==list(range(1,len(hist)+1)),key)
                    check(len({h[2] for h in hist})==1,"retry changed input")
                    check(hist[-1][1] in ("ok","ended_length") and
                          all(h[1] in ("RemoteDisconnected","http_522") for h in hist[:-1]),key)
                    if len(hist)>1:
                        recovered.add(i)
                    sent+=len(hist)
                check(sent==attempts,(m,stage,i))
                stat.update(attempts=sent, responses=rounds, retries=sent-rounds, resubmissions=rounds-1)
    check(not slots and len(recovered)==audit["retried_questions"], "unlinked attempts")
    check(seen=={(i,m) for i in range(1543) for m in "PRF"},"incomplete formal records")
    for m,s in stats.items():
        check(s["responses"]==audit["calls"][m] and s["retries"]==audit["recovered_transmissions"][m]
              and s["resubmissions"]==audit["structural_retries"].get(m,0),m)
    return {m:dict(c) for m,c in stats.items()}

def check_sources():
    """Resolve every archive alias, split binary and stored file to its original bytes."""
    support=EVIDENCE/"support"
    def child(folder, name):
        target=(folder/name).resolve()
        check(target.is_relative_to(folder),name)
        return target
    seen=set()
    archives={}
    with ExitStack() as stack, gzip.open(EVIDENCE/"sources.csv.gz","rt",encoding="utf8",newline="") as f:
        for row in csv.DictReader(f):
            name=row["source_path"]
            check(name not in seen, name)
            seen.add(name)
            location=row["location"]
            if row["kind"]=="file":
                raw=child(ROOT,location).read_bytes()
            elif row["kind"]=="parts":
                raw=b"".join(child(support,n).read_bytes() for n in location.split(";"))
            else:
                check(row["kind"]=="zip","unknown source storage type")
                if location not in archives:
                    z=stack.enter_context(zipfile.ZipFile(child(support,location)))
                    check(len(z.namelist())==len(set(z.namelist())),location)
                    archives[location]=z
                raw=archives[location].read(row["member"])
            check(len(raw)==int(row["bytes"]) and sha(raw)==row["sha256"],name)
    check(len(seen)==33438,"missing supporting paths")
    spec=json.loads((ROOT/"reproduction/replay/protocol.json").read_bytes())
    with zipfile.ZipFile(support/"STARD-source.zip") as z:
        for file,h in spec["source_sha256"].items():
            check(sha(z.read(file))==h,file)
        check(z.read("LICENSE")== (ROOT/"reproduction/replay/STARD-LICENSE").read_bytes(),"STARD license")
    print(f"Verified {len(seen):,} additional research paths and 5 pinned STARD inputs.")

def main():
    for line in (EVIDENCE/"SHA256SUMS").read_text("utf8").splitlines():
        h,rel=line.split("  ",1)
        path=(EVIDENCE/rel).resolve()
        check(path.is_relative_to(EVIDENCE) and sha(path.read_bytes())==h,rel)
    actual=receipts()
    check(actual==json.loads((EVIDENCE/"summary.json").read_bytes()),"summary mismatch")
    check_sources()
    print("PASS: 43,932 unique receipts and matching markers; 18 stages; 15,336 formal attempts mapped to 4,629 traces.")
    for m,s in actual["formal"].items():
        print(m, s)

if __name__=="__main__":
    main()
