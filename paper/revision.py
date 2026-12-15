"""Reconstruct the revised paper from validated replay rows and paired-analysis outputs."""
from collections import Counter, defaultdict
import csv
import json
from math import fsum, isclose, log2
from pathlib import Path
from statistics import fmean
import sys

ROOT = Path(__file__).resolve().parents[1]
REPLAY = ROOT / "reproduction/replay"
sys.path.insert(0, str(REPLAY))
from metrics import bootstrap, REPS, SEED
from paper.uncertainty import analyze
from schema import PILOT

METHODS = ("E1", "E12", "E12P", "R", "P", "F")


def records(name):
    with (REPLAY / (name + ".jsonl")).open(encoding="utf8") as stream:
        yield from map(json.loads, stream)


def discounted(ranking, gold):
    weights = [1 / log2(rank + 1) for rank in range(1, 11)]
    # E1 can return fewer than ten positive-score items; IDCG still uses k=10.
    assert len(ranking) <= 10
    return (fsum(weights[j] for j, doc in enumerate(ranking) if doc in gold)
            / fsum(weights[:len(gold)]))


def write_csv(path, rows):
    with path.open("x", encoding="utf-8-sig", newline="") as out:
        csv.writer(out, lineterminator="\n").writerows(rows)


def number(v, signed=False):
    return format(v, "+.2f" if signed else ".2f").replace("-", "−")


def make_tables(tables, scores, intervals, shared, extra, breakdown, zh):
    """Translate the unchanged cells of Tables II-IV and VI without re-keying numbers."""
    def labels(en, cn):
        return (cn if zh else en).split("|")

    t1 = [labels("Pipeline|R@1|R@5|R@10|nDCG|Hits|Full",
                 "检索流程|R@1|R@5|R@10|nDCG|命中数|全命中")]
    names = labels("BM25 (raw)|Fixed|Seed list|Rerank only|Selective|Autonomous",
                   "原问题 BM25|固定检索|初始列表|仅重排|选择性补检|自主检索")
    for method, name in zip(METHODS, names, strict=True):
        s = scores[method]
        t1.append([name, *[number(100*s[f"recall{k}"]) for k in (1, 5, 10)],
                   f"{s['ndcg10']:.4f}", f"{s['hits']:,}", f"{s['full']:,}"])

    def retitle(n, header, first):
        return [header] + [[label, *row[1:]]
                           for label, row in zip(first, tables[str(n)][1:], strict=True)]

    t2 = retitle(2, labels("Comparison|Δ|95% CI|Wins|Ties|Losses","比较|Δ|95% 区间|胜|平|负"),
                 labels("Auto. vs. selective|Auto. vs. fixed|Selective vs. fixed|Selective vs. seed",
                        "自主与补检|自主与固定|补检与固定|补检与初始"))
    t3 = retitle(3, labels("Coverage|N|Fixed|Sel.|Auto.|Δ|95% CI","覆盖情况|题数|固定|补检|自主|Δ|95% 区间"),
                 labels("All|Incomplete|Full","全部|不完整|完整"))
    def estimate(v):
        avg, lo, hi = v
        return [number(avg,True),f"[{number(lo)}, {number(hi)}]"]
    t4 = [labels("Depth|N inc.|Δ inc.|95% CI inc.|N full|Δ full|95% CI full",
                 "深度|不完整题数|不完整差值|不完整区间|完整题数|完整差值|完整区间")]
    for d in extra["reference_depth"]:
        t4.append([f"{d['depth']:,}",f"{d['gap']:,}",*estimate(d["gap_P"]),
                   f"{d['full']:,}",*estimate(d["full_P"])])
    t5 = [labels("Baseline|Candidates|Gains|Losses|D(A)|95% CI","对照|候选类别|新增|减少|D(A)|95% 区间")]
    types = labels("Exclusive|Shared|In seed|Outside seed","独有|共有|初始列表内|初始列表外")
    for j, row in enumerate(tables["5"][1:]):
        baseline = labels("Selective|Fixed", "补检|固定")[j//2]
        t5.append([baseline, types[j%2], *row[2:]])
        if j == 1:
            for k, title in zip(("in_seed","outside_seed"), types[2:], strict=True):
                counts = shared[k]
                avg, lo, hi = intervals[k]
                t5.append(["",title,str(counts["F_only"]),str(counts["P_only"]),
                           number(avg, True),f"[{number(lo)}, {number(hi)}]"])
                if k == "in_seed":
                    for sub, name, key in (("unchanged",labels("No search","未补检"),"seed_no_search"),
                                           ("expanded",labels("Expanded","已补检"),"seed_expanded")):
                        split = breakdown[sub]
                        t5.append(["",name[0],str(split["F_only"]),str(split["P_only"]),
                                   *estimate(extra[key])])
    t6 = retitle(6, labels("Seed list|N|Search|Rate|Up|Same|Down","初始列表|题数|补检|补检率|提高|不变|降低"),
                 labels("Incomplete|Full|All","不完整|完整|合计"))
    return [t1,t2,t3,t4,t5,t6]


def reconstruct(folder, paired_dir, output):
    """folder contains the verified 05/06 computations, not the new answer key."""
    output.mkdir()
    audit = json.loads((folder / "05_audit.json").read_bytes())
    detail = json.loads((folder / "06_data.json").read_bytes())
    paired = json.loads((paired_dir / "summaries.json").read_bytes())
    original = json.loads((ROOT / "reproduction/ranking_check.json").read_bytes())["scores"]
    gold, groups = {}, defaultdict(list)
    for row in records("evaluation/index"):
        q = row["qid"]
        gold[q] = set(row["positive_ids"])
        groups[row["group"]].append(q)
    questions = sorted(gold)
    assert questions == list(range(1543)) and len(groups) == 1536
    ranks = {(r["qid"], r["method"]): r["ordered_doc_ids"] for r in records("predictions")}
    pools = {(r["qid"], "E12"): set(r["seed"]["e6"] + r["seed"]["e7"]) for r in records("baselines")}
    ops = {}
    for row in records("traces"):
        i, m = row["qid"], row["method"]
        if m not in ("P","F"):
            continue
        events = row["trace"]["events"]
        ops[i,m] = [e["op"] for e in events]
        pool = set(ranks[i,"E12P"] if m == "P" else [])
        for e in events:
            pool.update(e.get("ids", []))
        assert set(ranks[i,m]) <= pool
        pools[i,m] = pool

    hits = {(i,m): gold[i].intersection(ranks[i,m]) for i in questions for m in METHODS}
    def recall(i,m,k=10):
        return len(gold[i].intersection(ranks[i,m][:k])) / len(gold[i])
    def shortfall(i,m):
        return min(10,len(gold[i] & pools[i,m])) / len(gold[i]) - recall(i,m)

    scores = {}
    for m in METHODS:
        def reciprocal(i):
            return next((1/j for j,d in enumerate(ranks[i,m],1) if d in gold[i]), 0)
        s = {f"recall{k}": fmean(recall(i,m,k) for i in questions) for k in (1,3,5,10)}
        s.update(ndcg10=fmean(discounted(ranks[i,m],gold[i]) for i in questions),
                 mrr10=fmean(reciprocal(i) for i in questions),
                 top1=fmean(ranks[i,m][0] in gold[i] for i in questions),
                 first_hits=sum(ranks[i,m][0] in gold[i] for i in questions),
                 hits=sum(len(hits[i,m]) for i in questions),
                 full=sum(hits[i,m]==gold[i] for i in questions))
        for field, value in original[m].items():
            assert isclose(s[field],value,abs_tol=1e-12), (m,field)
        if m in ("F","P","E12"):
            s.update(mean_pool=fmean(len(pools[i,m]) for i in questions),
                     shortfall_pp=100*fmean(shortfall(i,m) for i in questions),
                     max_pool_positives=max(len(pools[i,m]&gold[i]) for i in questions))
            s["ceiling_pct"] = 100*s["recall10"] + s["shortfall_pp"]
        scores[m] = s

    shared = {name: Counter() for name in ("in_seed","outside_seed")}
    pairs = [["qid","doc","in_seed","expanded","in_F10","in_P10","n_labels"]]
    header = ["qid","n_labels","pool_F","pool_P","P_expanded","S_F","S_P",
              "R10_F","R10_P","in_seed","outside_seed","ndcg10","r1_pp"]
    rows = [header]
    for i in questions:
        seed = set(ranks[i,"E12P"])
        expanded = pools[i,"P"] != seed
        assert seed <= pools[i,"P"] and expanded == ("supplement" in ops[i,"P"])
        delta = Counter()
        for d in sorted(gold[i] & pools[i,"P"] & pools[i,"F"]):
            kind = "in_seed" if d in seed else "outside_seed"
            f, p = int(d in hits[i,"F"]), int(d in hits[i,"P"])
            outcome = (("neither","P_only"),("F_only","both"))[f][p]
            shared[kind][outcome] += 1
            delta[kind] += f-p
            pairs.append([i,d,int(d in seed),int(expanded),f,p,len(gold[i])])
        rows.append([i,len(gold[i]),len(pools[i,"F"]),len(pools[i,"P"]),int(expanded),
                     shortfall(i,"F"),shortfall(i,"P"),recall(i,"F"),recall(i,"P"),
                     100*delta["in_seed"]/len(gold[i]),100*delta["outside_seed"]/len(gold[i]),
                     discounted(ranks[i,"F"],gold[i])-discounted(ranks[i,"P"],gold[i]),
                     100*(recall(i,"F",1)-recall(i,"P",1))])
    write_csv(output/"shared_pairs.csv",pairs)


    # All four contrasts use the identical draw of clusters and the full denominator.
    columns = list(zip(*[row[-4:] for row in rows[1:]]))
    intervals = {key:[fmean(col),*ci] for key,col,ci in
                 zip(header[-4:],columns,bootstrap(groups,columns,REPS),strict=True)}
    both = json.loads((folder/"journal_intervals.json").read_bytes())["P_both"][0]
    assert isclose(sum(intervals[k][0] for k in shared),both,abs_tol=1e-10)
    bins = []
    for low in range(1,201,50):
        group = [r for r in rows[1:] if low <= r[2] < low+50]
        bins.append(dict(low=low,high=low+49,n=len(group),
                         F=100*fmean(r[5] for r in group),P=100*fmean(r[6] for r in group),
                         gain=100*fmean(r[7]-r[8] for r in group)))
    assert sum(r["n"] for r in bins) == len(gold)
    extra,curve_ci,full = analyze(ROOT,groups,gold,recall,rows[1:],bins,SEED,REPS)
    assert isclose(extra["seed_no_search"][0]+extra["seed_expanded"][0],intervals["in_seed"][0],abs_tol=1e-10)
    for d in extra["reference_depth"]:
        for g, key in (("full","all"),("gap","gap")):
            ref = paired["strata"][str(d["depth"])+key]
            assert d[g] == ref["n"]
            for m in ("P","E12"):
                assert isclose(d[g+"_"+m][0],100*(ref["macro"]["F"]-ref["macro"][m]),abs_tol=1e-10)
                if d["depth"] == 200:
                    source = paired["ci_pp"][f"F-{m}:200{key}"]
                    assert all(isclose(x,y,abs_tol=1e-10) for x,y in zip(d[g+"_"+m],source,strict=True))
    for method,series in curve_ci.items():
        for k, (point,_,_) in enumerate(series):
            assert isclose(point,audit["curves"]["F"][k]-audit["curves"][method][k],abs_tol=1e-10)
    header.extend(f"full_{d}" for d in full)
    for row in rows[1:]:
        row.extend(flags[row[0]] for flags in full.values())
    write_csv(output/"questions.csv",rows)
    figs = dict(curve_ci=curve_ci,curves=audit["curves"],breakdown=audit["breakdown"],
                matrix=detail["matrix"],pool_size=bins,bins=detail["bins"])
    tables = {**audit["tables"], **detail["tables"]}
    more = [i for i in questions if len(gold[i]&pools[i,"F"]) > len(gold[i]&pools[i,"P"])]
    flat = [i for i in more if recall(i,"F") <= recall(i,"P")]
    down = [i for i in flat if recall(i,"F") < recall(i,"P")]
    follow = Counter()
    for i in questions:
        initial = hits[i,"E12P"]
        added = gold[i]-initial
        if not added or "supplement" not in ops[i,"P"]:
            continue
        outcome = ("not_found" if not added&pools[i,"P"] else
                   "not_selected" if not added&hits[i,"P"] else
                   "offset" if len(hits[i,"P"]) <= len(initial) else "improved")
        follow[outcome] += 1
    ceiling, gap = audit["breakdown"]["P"][0][:2]
    outside = 100*fmean(
        (len((gold[i]&pools[i,"F"])-pools[i,"P"]-hits[i,"F"])
        -len((gold[i]&pools[i,"P"])-pools[i,"F"]-hits[i,"P"])) / len(gold[i])
        for i in questions)
    assert isclose(gap, outside-both, abs_tol=1e-10)
    breakdown = {}
    for expanded in (0,1):
        sub = [r for r in pairs[1:] if r[2] and r[3]==expanded]
        breakdown["expanded" if expanded else "unchanged"] = dict(
            pairs=len(sub),P_only=sum(r[4:6]==[0,1] for r in sub),F_only=sum(r[4:6]==[1,0] for r in sub))
    for zh in (False, True):
        dest = output/"zh" if zh else output
        dest.mkdir(exist_ok=True)
        args = tables,scores,intervals,shared,extra,breakdown,zh
        for num, data in enumerate(make_tables(*args),1):
            write_csv(dest/f"table{num}.csv",data)
    by_coverage = {}
    for key in ("200gap","200all"):
        group = paired["strata"][key]
        by_coverage[key] = 100*group["multi"]/group["n"]
    counts = Counter(op for i in questions for op in ops[i,"F"])
    replays = {
        "diagnostics":extra,
        "short_BM25":{str(i):len(ranks[i,"E1"]) for i in questions if len(ranks[i,"E1"])<10},
        "without_pilot":{m:100*fmean(recall(i,m) for i in questions if i not in PILOT) for m in ("F","P")},
        "omitted_F":{kind:dict(pairs=len(s),misses=sum(d not in hits[i,"F"] for i,d in s),
                                pct=100*fmean(d not in hits[i,"F"] for i,d in s))
                     for kind,s in ((name,[(i,d) for i in questions for d in gold[i]&pools[i,"F"]
                                     if (d in pools[i,"P"])==common])
                                    for name,common in (("shared",True),("exclusive",False)))},
        "bootstrap": dict(seed=SEED,draws=REPS,clusters=len(groups)),
        "dataset": dict(questions=len(gold),pairs=sum(map(len,gold.values())),
                        single=sum(len(g)==1 for g in gold.values()),multiple=sum(len(g)>1 for g in gold.values())),
        "scores":scores, "intervals":intervals,
        "fixed_stage_recall_pct": {k:[100*x for x in paired["original"][k][:2]] for k in ("E4","E6","E7")},
        "shortfall": dict(ceiling_gain_pp=ceiling,gap_pp=gap,offset_pct=100*gap/ceiling,
                          exclusive_pp=outside,shared_pp=-both,exclusive_pct=100*outside/gap,shared_pct=-100*both/gap),
        "more_available": dict(n=len(more),better=len(more)-len(flat),equal=len(flat)-len(down),worse=len(down),
            no_gain_exclusive=sum(len((gold[i]&pools[i,"F"])-pools[i,"P"]) for i in flat),
            no_gain_selected=sum(len(hits[i,"F"]-pools[i,"P"]) for i in flat),
            worse_all_P_hits_available=sum(hits[i,"P"]<=pools[i,"F"] for i in down)),
        "strata_CI_pp":{k:v for k,v in paired["ci_pp"].items() if k.startswith("F-P:")},
        "multi_pct":by_coverage,"weighted_contribution_pp":audit["weighted"],
        "moved_200_to_1000":paired["strata"]["1000all"]["n"]-paired["strata"]["200all"]["n"],
        "shared":shared, "shared_seed_by_expansion":breakdown, "supplement":follow,
        "F_retrievals_mean":(counts.total()-counts["audit"])/len(gold),
        "F_original_first":sum(ops[i,"F"][0]=="original" for i in questions),
        "F_audit_questions":sum("audit" in ops[i,"F"] for i in questions),
        "P_extra_mean":fmean(ops[i,"P"].count("supplement") for i in questions),
        "outside_reference_by_tool":{k:v["external"] for k,v in paired["tools"].items()},
        "outside_reference_F_hits":sum(r[3] for r in detail["bins"][2:]),
        "outside_reference_delta":sum(r[3]-r[2] for r in detail["bins"][2:]),
        "inside_reference_delta":sum(r[3]-r[2] for r in detail["bins"][:2]),
    }
    for name, values in (("figure_data",figs),("article_analysis",replays)):
        with (output/f"{name}.json").open("x",encoding="utf8",newline="\n") as f:
            json.dump(values,f,indent=2,sort_keys=True,allow_nan=False)
            f.write("\n")


def compare(actual, expected):
    """Match every export against the release, allowing only floating-point noise."""
    def check(left, right, key):
        if isinstance(right,dict):
            assert left.keys()==right.keys(), key
            for name in right:
                check(left[name],right[name],key+"."+name)
        elif isinstance(right,list):
            for j,(a,b) in enumerate(zip(left,right,strict=True)):
                check(a,b,f"{key}[{j}]")
        elif isinstance(right,float):
            assert isclose(left,right,rel_tol=0,abs_tol=1e-10), (key,left,right)
        else:
            assert left==right, (key,left,right)
    for name in ("article_analysis.json","figure_data.json"):
        check(json.loads((actual/name).read_bytes()),json.loads((expected/name).read_bytes()),name)
    for lang in ("","zh"):
        for num in range(1,7):
            path=Path(lang)/f"table{num}.csv"
            assert (actual/path).read_bytes()==(expected/path).read_bytes(), path
    for path in ("questions.csv", "shared_pairs.csv"):
        with (actual/path).open(encoding="utf-8-sig") as a, (expected/path).open(encoding="utf-8-sig") as b:
            for i,(x,y) in enumerate(zip(csv.reader(a),csv.reader(b),strict=True)):
                if i == 0 or path == "shared_pairs.csv":
                    assert x == y, (path,i)
                else:
                    assert x[:5] == y[:5], (path,i)
                    check(list(map(float,x[5:])),list(map(float,y[5:])),f"{path}:{i}")
