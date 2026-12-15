"""Optional prospective replication of E18 from the released E6/E7 seeds."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
REPLAY = ROOT / "reproduction/replay"
SPEC = json.loads((REPLAY / "protocol.json").read_bytes())

def read_source(source, name):
    path = source / name
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SPEC["source_sha256"][name]:
        raise ValueError("Pinned file required: " + name)
    return raw.decode("utf-8-sig").splitlines()

def questions(source):
    mask = re.compile(r"https?://\S+|[\w.+-]+@[\w.-]+|(?<!\d)\d{7,}[Xx]?|(?:电话|手机号|微信号|QQ号|身份证号|姓名)[：:是为 ]+[\w-]+")
    result = {}
    for split in ("train", "dev"):
        for row in read_source(source, split + ".query.txt"):
            key, text = row.split("\t", 1)
            i = int(key)
            q = unicodedata.normalize("NFKC", text).strip()
            result[i] = q if i == 104 and "姓名为公司的法定代表人" in q else mask.sub("某信息", q)
    assert set(result) == set(range(1543))
    return result

class Retrieval:
    def __init__(self, source, rank, cache):
        rank.tok.tmp_dir = str(cache)
        rank.DATA = source
        self.rank = rank
        self.articles = {}
        for line in read_source(source, "corpus.jsonl"):
            row = json.loads(line)
            self.articles[row["id"]] = row["name"], row["content"]
        # Same vocabulary and scoring as library16.build; keep postings in memory.
        terms = ((i, rank.normalize(t) + "\n" + rank.normalize(body), "", {})
                 for i, (t, body) in self.articles.items())
        self.index = rank.Corpus(terms)

    def search(self, q):
        return self.index.rank(self.rank.normalize(q))

def send(i, stage, body):
    import urllib.request
    # Never forward the authorization header to a redirect target.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None
    req = urllib.request.Request("https://api.deepseek.com/chat/completions", data=body, headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["DEEPSEEK_API_KEY"]})
    with urllib.request.build_opener(NoRedirect).open(req, timeout=360) as response:
        reply = json.load(response)
    result = reply["choices"][0]
    msg = result["message"]
    if result["finish_reason"] not in ("stop", "length"):
        raise RuntimeError(f"Unknown completion status for {i}/{stage}. Check the provider before retrying.")
    return dict(model=json.loads(body)["model"], payload=hashlib.sha256(body).hexdigest(),
                status="ok" if result["finish_reason"] == "stop" else "ended_length",
                raw=msg["content"] or "", reasoning_signal=bool(msg.get("reasoning_content")), attempts=1)

def private_commit(file, data):
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Portable no-overwrite receipt storage. A failed write requires manual inspection.
    with file.open("xb") as fp:
        fp.write(json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf8"))
        fp.flush()
        os.fsync(fp.fileno())

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--live", action="store_true", help="Send queries and articles to the paid service")
    parser.add_argument("--private-dir", type=Path, help="Required for live calls, outside this repo")
    args = parser.parse_args()
    if not __debug__ or sys.version_info < (3,12) or not sys.flags.utf8_mode:
        parser.error("Use python -B -X utf8, without -O")
    if args.start < 0 or args.count < 1 or args.start + args.count > 1543:
        parser.error("Range must be within [0, 1543)")
    if args.live:
        if not os.environ.get("DEEPSEEK_API_KEY") or not args.private_dir:
            parser.error("Live access requires DEEPSEEK_API_KEY and --private-dir")
        if args.private_dir.resolve().is_relative_to(ROOT):
            parser.error("Private storage must be outside this checkout")
        args.private_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    sys.path[:0] = [str(ROOT / "scripts/policy"), str(ROOT / "experiments/stard_paper_io_v1_20261214")]
    import agent_af as af
    import record
    from library16 import rank
    from schema import baselines
    record.commit = private_commit
    queries = questions(args.source)
    rows = [json.loads(x) for x in (REPLAY / "baselines.jsonl").read_bytes().splitlines()]
    seeds = {x["qid"]: x["seed"] for x in rows}
    with tempfile.TemporaryDirectory() as cache:
        db = Retrieval(args.source, rank, cache)
        for i in range(args.start, args.start + args.count):
            q = queries[i]
            fixed = baselines(seeds[i])
            # E1 and E18 use separate historical preprocessing; count matches, do not change the E18 inputs.
            hits = [d for d, _ in db.search(q)[:10]]
            assert len(hits) == 10 and len(set(hits)) == 10
            plan = af.base.request("plan", {"question": q})
            free = af.request("action1", af.Free(db,q).view())
            for body in (plan, free):
                req = json.loads(body)
                assert req["model"] == SPEC["model"] and req["reasoning_effort"] == "high"
                assert req["thinking"]["type"] == "enabled"
                assert json.loads(req["messages"][-1]["content"]) == {"question": q}
            if args.live:
                out = record.collect(args.private_dir, af, db, i, q, seeds[i], send)
                print(i, {arm: len(out[arm]["ranking"]) for arm in ("R","P","F")}, flush=True)
            else:
                print(i, "E1 matches:", hits == fixed["E1"], "P/F first requests checked; no API calls.")

if __name__ == "__main__":
    main()

