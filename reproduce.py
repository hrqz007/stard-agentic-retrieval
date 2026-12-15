"""Offline reproduction from the frozen rankings. No experiment runner imports."""
import argparse
from collections import defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
REPLAY = ROOT / "reproduction"
EXPS = ROOT / "experiments"
PAIR = "stard_paired_analysis_20261214"
INPUTS = ("failure", "formal_e18prf", "recovery", "gap", "fulljudge")

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def run(folder, *args):
    result = subprocess.run([sys.executable, "-B", "-S", "-X", "utf8", *args],
                            cwd=folder, stdout=subprocess.PIPE, encoding="utf8", check=True)
    if result.stdout and not str(args[0]).endswith(("audit.py", "check.py", "intervals.py")):
        print(result.stdout.strip().splitlines()[-1][:135], flush=True)

def verify_ranks(z, tails):
    """Independent check of the paired reference ranks used in Tables III and IV."""
    def records(name):
        return map(json.loads, z.open("stard_failure_1543_20261214/" + name + ".jsonl"))
    prefixes = {x["i"]: x for x in records("prefix")}
    target = {(x["qid"], x["doc"]): x for x in records("targets")}
    index = REPLAY / "replay/evaluation/index.jsonl"
    labels = {x["qid"]: x["positive_ids"] for x in map(json.loads, index.read_bytes().splitlines())}
    require(len(prefixes) == len(labels) == 1543 and len(target) == 2717, "reference size")
    for tail in tails:
        with gzip.open(tail, "rb") as fp:
            for qid, a, b in map(json.loads, fp):
                row = prefixes.pop(qid)
                original, rewrite = row["a"] + a, row["b"] + b
                score = defaultdict(float)
                for seq in (original, rewrite):
                    for pos, doc in enumerate(seq[:100], 1):
                        score[doc] += 1 / (60 + pos)
                fusion = sorted(score, key=lambda d: (-score[d], d))[:10]
                require(fusion == row["f"], f"RRF mismatch: {qid}")
                for name, seq in [("original",original), ("rewrite",rewrite), ("fusion10",fusion)]:
                    positions = {d: rank for rank, d in enumerate(seq, 1)}
                    require(len(positions) == len(seq), f"duplicate article: {qid}")
                    for d in labels[qid]:
                        require(positions.get(d, 0) == target[qid,d][name], f"{qid}:{d} {name}")
    require(not prefixes, "incomplete tail")
    print("Verified all 2,717 annotated pairs against both BM25 rankings and RRF.")

def archive():
    folder = ROOT / "archive"
    sources = json.loads((folder / "source-map.json").read_bytes())
    for name, item in sources.items():
        path = (ROOT / item["file"]).resolve()
        require(path.is_relative_to(EXPS) and hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"], name)
    print(f"Verified {len(sources)} source paths against the server inventory.")
    files = json.loads((folder / "index.json").read_bytes())
    tails = sorted(folder.glob("tail-*.jsonl.gz"))
    with zipfile.ZipFile(folder / "rankings.zip") as z:
        require(len(set(z.namelist())) == len(z.namelist()), "duplicate member")
        verify_ranks(z, tails)
        require(set(files) == set(z.namelist()) | {x.name for x in tails}, "archive list")
        for name, meta in files.items():
            data = gzip.decompress((folder / name).read_bytes()) if name.endswith(".gz") else z.read(name)
            require(hashlib.sha256(data).hexdigest() == meta["sha256"]
                    and len(data) == meta["bytes"] and data.count(b"\n") == meta["rows"], name)
    print(f"Verified {len(files)} numeric history files/chunks.", flush=True)

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--quick", action="store_true", help="Core replay and supplemental checks only")
    ap.add_argument("--source", type=Path, help="Optional local STARD source directory")
    ap.add_argument("--out", type=Path, help="New directory for reconstructed results")
    args = ap.parse_args()
    require(sys.version_info >= (3, 12) and __debug__, "Use Python 3.12+ without -O")
    if args.out and (args.out.exists() or args.quick):
        ap.error("--out requires a new path and a full run")
    run(REPLAY, "verify.py")
    if args.source:
        run(REPLAY / "replay", "replay.py", "--source", args.source.resolve())
    with (REPLAY / "replay/tables/main.csv").open(encoding="utf8") as handle:
        metrics = {r["method"]: float(r["recall10"]) for r in csv.DictReader(handle) if r["scope"] == "all"}
    print("Macro R@10: " + " | ".join(f"{m} {metrics[m]:.2%}" for m in ("E12", "P", "F")), flush=True)
    if args.quick:
        return
    archive()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        ex = work / "experiments"
        for stage in INPUTS:
            path = f"stard_{stage}_1543_20261214"
            shutil.copytree(EXPS / path, ex / path)
        pair = ex / PAIR
        pair.mkdir()
        shutil.copyfile(EXPS / PAIR / "analyze.py", pair / "analyze.py")
        run(pair, "analyze.py", "analysis")
        for name in ("counts.csv", "summaries.json"):
            path = Path(PAIR) / "analysis" / name
            require((ex / path).read_bytes() == (EXPS / path).read_bytes(), str(path))
        shutil.copytree(REPLAY / "replay", work / "reproduction/replay")
        paper = work / "paper"
        paper.mkdir()
        for script, output in [("intervals.py","journal_intervals.json"),
                               ("05_audit.py","05_audit.json"), ("06_check.py","06_data.json")]:
            shutil.copyfile(ROOT / "paper" / script, paper / script)
            run(paper, script)
            read = lambda p: json.loads((p / output).read_bytes())
            require(read(paper) == read(ROOT / "paper"), output)
        tables = {}
        for name in ("05_audit.json", "06_data.json"):
            tables.update(json.loads((paper / name).read_bytes())["tables"])
        require(len(tables) == 6, "incomplete manuscript tables")
        run(work, ROOT / "paper/audit_more227.py", REPLAY / "replay", work / "cases")
        for name in ("逐题分解-227.csv", "逐条去向-575.csv"):
            require((work / "cases" / name).read_bytes() == (ROOT / "paper/RQ2-227" / name).read_bytes(), name)
        from paper.revision import reconstruct, compare
        results = work / "revised"
        reconstruct(paper, pair / "analysis", results)
        compare(results, ROOT / "paper/results")
        if args.out:
            shutil.copytree(results, args.out)
            shutil.copytree(work / "cases", args.out / "RQ2-227")
            for file in [*paper.glob("*.json"), *(pair / "analysis").iterdir()]:
                shutil.copyfile(file, args.out / file.name)
    print("PASS: six revised tables in both languages, six figure inputs and article statistics verified.")

if __name__ == "__main__":
    main()

