"""Pointwise intervals for cutoffs, coverage, observed pool sizes and seed strata."""
from collections import Counter
from math import fsum, isclose
from random import Random
from statistics import fmean
import gzip
import json


def paired(groups, contrasts, seed, draws):
    # Each column is a pair of question-level numerator and denominator vectors.
    # Resample clusters once per draw, using a fresh denominator for each subgroup.
    clusters = list(groups.values())
    vectors = list(contrasts.values())
    columns = [v for pair in vectors for v in pair]
    compressed = [tuple(fsum(v[i] for i in group) for v in columns) for group in clusters]
    uniq = list(dict.fromkeys(compressed))
    index = {v:j for j,v in enumerate(uniq)}
    ids = [index[v] for v in compressed]
    sparse = [[(i,x) for i,x in enumerate(col) if x] for col in zip(*uniq)]
    rng = Random(seed)
    samples = [[] for _ in vectors]
    for _ in range(draws):
        freq = Counter(rng.choices(ids,k=len(ids)))
        values = [fsum(x*freq[i] for i,x in col) for col in sparse]
        for j, dest in enumerate(samples):
            dest.append(values[2*j] / values[2*j+1])

    def percentile(ordered,p):
        j,f = divmod(p*(len(ordered)-1),1)
        return ordered[int(j)]*(1-f)+ordered[int(j)+1]*f

    answer = {}
    for (key,(nums,dens)),values in zip(contrasts.items(),samples,strict=True):
        values.sort()
        answer[key] = [fsum(nums)/sum(dens),percentile(values,.025),percentile(values,.975)]
    return answer


def analyze(root, groups, gold, recall, rows, bins, seed, draws):
    qids = list(range(len(rows)))
    path = root/'experiments/stard_failure_1543_20261214/build/tables.json.gz'
    cases = json.loads(gzip.decompress(path.read_bytes()))['cases']
    depths = (50,100,200,500,1000)
    full = {d:[] for d in depths}
    for i,*_,labels in cases:
        assert gold[i] == {l[0] for l in labels}
        for d in depths:
            assert i == len(full[d])
            full[d].append(int(all(0<a<=d or 0<b<=d or 0<c<=10 for _,a,b,c in labels)))
    assert len(full[200]) == len(rows)
    all_rows = [1]*len(rows)
    def diff(m,k):
        return [100*(recall(i,"F",k)-recall(i,m,k)) for i in qids]

    contrasts = {}
    for m in ("P","E12"):
        for k in range(1,11):
            contrasts[f"rank_{m}_{k}"] = (diff(m,k),all_rows)
    def subset(key, values, flags):
        contrasts[key] = ([x*y for x,y in zip(values,flags,strict=True)],flags)

    depth_rows = []
    for d,flags in full.items():
        depth_rows.append(dict(depth=d,full=sum(flags),gap=len(rows)-sum(flags)))
        for label,mask in (("full",flags),("gap",[1-v for v in flags])):
            for m in ("P","E12"):
                subset(f"d{d}_{label}_{m}",diff(m,10),mask)
    for j,b in enumerate(bins):
        mask = [int(b["low"]<=row[2]<=b["high"]) for row in rows]
        assert sum(mask)==b["n"]
        subset(f"pool_{j}",diff("P",10),mask)
        gap = sum(flag*(1-covered) for flag,covered in zip(mask,full[200],strict=True))
        b.update(incomplete=gap,incomplete_pct=100*gap/b["n"])
    for expand in (0,1):
        # Not a conditional mean: preserve all questions in the denominator of D(A).
        contrasts[f"seed_{expand}"] = ([row[9] if row[4]==expand else 0 for row in rows],all_rows)

    ci = paired(groups,contrasts,seed,draws)
    for d in depth_rows:
        for group in ("gap","full"):
            for m in ("P","E12"):
                d[group+"_"+m] = ci[f"d{d['depth']}_{group}_{m}"]
    for i,b in enumerate(bins):
        effect,lo,hi = ci[f"pool_{i}"]
        assert isclose(b["gain"],effect,abs_tol=1e-10)
        b.update(lo=lo,hi=hi)
    curves = {m:[ci[f"rank_{m}_{k}"] for k in range(1,11)] for m in ("P","E12")}
    extra = dict(reference_depth=depth_rows,seed_no_search=ci["seed_0"],seed_expanded=ci["seed_1"],
                 unexpanded_questions=sum(1-row[4] for row in rows),
                 shortest_pool=min(row[2] for row in rows),
                 no_search_share_pct=100*ci["seed_0"][0]/fmean(row[9] for row in rows))
    return extra,curves,full
