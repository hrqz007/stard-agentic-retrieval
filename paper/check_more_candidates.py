"""Offline descriptive check for RQ2. No model, no retrieval, no result edits.
Usage: python check_more_candidates.py [path to the exported replay directory]
"""
from pathlib import Path
from collections import Counter
import sys, json

base = (Path(sys.argv[1]) if len(sys.argv)>1 else
        Path(__file__).resolve().parents[1]/"reproduction/replay")

def rows(file):
    with (base/file).open(encoding='utf-8-sig') as f:
        yield from map(json.loads,f)

gold = {r['qid']:set(r['positive_ids']) for r in rows('evaluation/index.jsonl')}
ranks = {(r['qid'],r['method']):r['ordered_doc_ids'] for r in rows('predictions.jsonl')}
assert len(gold)==1543 and sum(len(g) for g in gold.values())==2717
eligible = {}
for row in rows('traces.jsonl'):
    q,m = row['qid'],row['method']
    if m not in ('P','F'):
        continue
    ids = set(ranks[q,'E12P']) if m=='P' else set()
    for event in row['trace']['events']:
        ids.update(event.get('ids',[]))
    assert len(set(ranks[q,m]))==10 and set(ranks[q,m])<=ids
    eligible[q,m] = ids

def relevant(q,m):
    return eligible[q,m]&gold[q]

def shown(q,m):
    return set(ranks[q,m])&gold[q]

for method,n,k in [('P',2065,1983),('F',2274,2075)]:
    assert sum(len(relevant(q,method)) for q in gold)==n
    assert sum(len(shown(q,method)) for q in gold)==k

# Same question, identical nonzero denominator. Do not compare unlabelled pool sizes.
for strict in [False,True]:
    results=Counter()
    for q in gold:
        p,f = relevant(q,'P'),relevant(q,'F')
        if not (p<f if strict else len(p)<len(f)):
            continue
        change=len(shown(q,'F'))-len(shown(q,'P'))
        results['up' if change>0 else 'down' if change<0 else 'equal']+=1
    print('proper superset' if strict else 'higher positive count', results.total(),
          results, 'not improved: %.2f%%'%(100*(results['down']+results['equal'])/results.total()))
    assert [results[x] for x in ('up','equal','down')]==([161,56,7] if strict else [162,56,9])
for m in ('P','F'):
    positions={d:ranks[33,m].index(d)+1 if d in ranks[33,m] else None for d in sorted(gold[33])}
    print('qid 33',m,'in candidates',sorted(relevant(33,m)),'top10 ranks',positions)
