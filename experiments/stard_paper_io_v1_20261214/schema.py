"""Shared, closed schema for blinded records and independent table replay."""
import hashlib
import json
from pathlib import Path

ARMS = ("R", "P", "F")
METHODS = ("E1", "E12", "E12P", *ARMS)
PILOT = (586, 515, 950, 745, 416, 431, 571, 423, 1162, 511, 1277, 324, 712, 480, 1325)
N, NDOC = 1543, 55348
STEPS = {"plan", "check", "verify", "rank", "free_rank", "audit1", "audit2",
         *("action"+str(i) for i in range(1, 8))}
VERSION = "paper-io-1.0"
FROZEN = "0975086605fa9a94a917ebc15f647665a09d3d320b79fb5da35996da211e2c25"


def require(test, message):
    if not test:
        raise ValueError(message)


def pack(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                       separators=(",", ":")) + "\n").encode()


def sha(path):
    with Path(path).open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def load(path):
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    require(pack(data) == raw, "non-canonical JSON or duplicate field")
    return data


def lines(path):
    with Path(path).open("rb") as fp:
        for raw in fp:
            data = json.loads(raw)
            require(pack(data) == raw, "non-canonical JSONL or duplicate field")
            yield data


def fields(x, names):
    require(type(x) is dict and set(x) == set(names.split()), "unexpected or missing field")


def number(x, lo, hi):
    require(type(x) is int and lo <= x <= hi, "integer outside schema")
    return x


def docs(x, lo=0, hi=10):
    require(type(x) is list and lo <= len(x) <= hi, "wrong document count")
    for d in x:
        number(d, 0, NDOC-1)
    require(len(x) == len(set(x)), "duplicate document")
    return x


def fusion(e7, e6):
    scores = {}
    for ids in (e7, e6):
        for r, d in enumerate(docs(ids, 1), 1):
            scores[d] = scores.get(d, 0.0) + 1/(60+r)
    both = sorted(scores, key=lambda d: (-scores[d], d))[:10]
    protected = (e7[:5]+[d for d in both if d not in e7[:5]])[:10]
    return docs(both, 10), docs(protected, 10)


def baselines(seed):
    fields(seed, "bm25 e6 e7 strict6 strict7")
    both, protected = fusion(seed["e7"], seed["e6"])
    fusion(seed["strict7"], seed["strict6"])
    return dict(E1=docs(seed["bm25"]), E12=both, E12P=protected)


def evidence(rows, seen):
    require(type(rows) is list and 1 <= len(rows) <= 3, "invalid issue count")
    for state, d, s in rows:
        require(state in ("direct", "weak", "missing", "external"), "unknown evidence state")
        if state in ("direct", "weak"):
            require(number(d, 0, NDOC-1) in seen, "unseen evidence")
            number(s, 1, 99999)
        else:
            require(d is None and s is None, "unexpected evidence")


def check_steps(arm, trace, seed, valid):
    first = seed.copy() if arm != "F" else []
    seen = set(first)
    queries = audits = 0
    prior = {}
    first_check = None
    used = set()
    review = False
    for turn, event in enumerate(trace["events"], 1):
        op = event["op"]
        if arm == "F":
            require(queries < 5 and len(seen) < 200, "action after cap")
        if op in ("check", "verify", "audit"):
            fields(event, "op rows")
            evidence(event["rows"], seen)
            if op == "audit":
                audits += 1
                require(arm == "F" and seen and audits <= 2, "audit position")
            elif op == "check":
                require(arm != "F" and turn == 1, "unexpected check")
                first_check = event["rows"]
            else:
                require(arm == "P" and queries and not review and
                        len(first_check) == len(event["rows"]), "invalid verification")
                review = True
            continue
        fields(event, "op depth ids link")
        depth, link = event["depth"], event["link"]
        require(type(depth) is int and depth in (10,20,30,50,100,200), "invalid depth")
        found = docs(event["ids"], 0, depth)
        if arm == "P":
            require(first_check and not review and op == "supplement" and depth == 30, "invalid supplement")
            i = number(link, 0, len(first_check)-1)
            require(i not in used and first_check[i][0] in ("weak","missing"), "invalid issue")
            used.add(i)
        else:
            require(arm == "F" and op in ("original","keywords","rewrite","related","deepen"),
                    "unknown tool or retrieval in R")
            if op == "deepen":
                require(prior.get(number(link,1,turn-1), 201) < depth, "invalid deepening")
            elif op == "related":
                require(type(link) is list and len(link)==2 and
                        number(link[0],0,NDOC-1) in seen, "invalid anchor")
                number(link[1],1,99999)
            else:
                require(link is None, "extraneous link")
            if not queries:
                first = found
            prior[turn] = depth
        seen.update(found)
        queries += 1
    require(len(seen) <= 200, "candidate cap")
    if valid:
        if arm == "F":
            require(seen and (trace["stop"] == "limit") == (queries == 5 or len(seen)==200),
                    "incorrect termination")
        else:
            require(first_check and review == bool(queries), "missing check or verification")
            if arm=="P":
                require(bool(queries)==any(x[0] in ("weak","missing") for x in first_check),
                        "supplement trigger mismatch")
    return set(first), seen

def validate(row):
    fields(row, "qid seed P R F")
    number(row["qid"], 0, N-1)
    base = baselines(row["seed"])
    pools = {}
    for arm in ARMS:
        item = row[arm]
        fields(item, "status ranking trace")
        ok = item["status"] == "ok"
        require(ok or item["status"]=="invalid", "unresolved request")
        t = item["trace"]
        fields(t, "stop events calls")
        require(type(t["events"]) is list and type(t["calls"]) is list, "invalid trace")
        expected = (("limit","autonomous") if arm=="F" else ("fixed",)) if ok else ("invalid",)
        require(t["stop"] in expected, "invalid stop")
        first, pool = check_steps(arm, t, base["E12P"], ok)
        pools[arm] = (first, pool)
        n = min(len(pool),10) if ok else 0
        ranking = docs(item["ranking"],n,n)
        require(set(ranking) <= pool, "unseen selection")
        stages = []
        for stage, rounds, attempts, fixes in t["calls"]:
            require(stage in STEPS and stage not in stages, "invalid stage")
            number(rounds,1,2)
            number(attempts,rounds,4*rounds)
            number(fixes,0,8)
            stages.append(stage)
        if ok:
            if arm=="F":
                want = []
                audits = 0
                for i,event in enumerate(t["events"],1):
                    want.append(f"action{i}")
                    if event["op"]=="audit":
                        audits += 1
                        want.append(f"audit{audits}")
                if t["stop"]=="autonomous":
                    want.append("action"+str(len(t["events"])+1))
                want.append("free_rank")
            elif arm=="P":
                want=["plan","check"]+(["verify"] if len(t["events"])>1 else [])+["rank"]
            else:
                want=["rank"]
            require(stages==want, "incomplete call history")
        base[arm]=ranking
    p,r = row["P"]["trace"],row["R"]["trace"]
    require(r["events"] == p["events"][:1], "P/R initial checks differ")
    require(not row["R"]["ranking"] or set(row["R"]["ranking"])==set(base["E12P"]),
            "R must be a permutation")
    return base,pools
