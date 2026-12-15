"""Secondary paired decomposition of the archived rankings; no retrieval or model calls."""
from collections import defaultdict
from math import fsum, isclose
from pathlib import Path
import json, sys
from pathlib import Path
from collections import defaultdict
from statistics import fmean
import json,gzip
base=Path(__file__).resolve().parent
src=base.parent/'experiments'
d=base.parent/'reproduction/replay'
def rows(path):
    with (d/path).open(encoding='utf8') as stream:
        for line in stream:yield json.loads(line)
g={r['qid']:set(r['positive_ids']) for r in rows('evaluation/index.jsonl')}
assert len(g)==1543 and all(g.values())
print('questions, single, multi, labels, clusters:',len(g),sum(len(v)==1 for v in g.values()),sum(len(v)>1 for v in g.values()),sum(map(len,g.values())),len({r['group'] for r in rows('evaluation/index.jsonl')}))
pred={(r['qid'],r['method']):r['ordered_doc_ids'] for r in rows('predictions.jsonl')}
pools={(r['qid'],'E12'):set(r['seed']['e6']+r['seed']['e7']) for r in rows('baselines.jsonl')}
for r in rows('traces.jsonl'):
    i,m=r['qid'],r['method']
    if m not in ('F','P'): continue
    pools[i,m]=set(pred[i,'E12P'] if m=='P' else []).union(*(e['ids'] for e in r['trace']['events'] if 'ids' in e))
p=json.loads((src/'stard_paired_analysis_20261214/analysis/summaries.json').read_text('utf8'))


T=d/'tables'
BASE=base
SRC=src
gold=g
pool=pools
ci=p['ci_pp']
def hits(q,m):return gold[q]&set(pred[q,m])

sys.path.insert(0,str(d))
from metrics import bootstrap, SEED, REPS
assert (SEED,REPS)==(20261214,10000)
clusters=defaultdict(list)
for l in (T.parent/'evaluation/index.jsonl').read_text(encoding='utf8').splitlines():
    q=json.loads(l)
    clusters[q['group']].append(q['qid'])
assert len(clusters)==1536 and set(gold)==set(range(1543))
series={}
for m in ('E12','P'):
    xs,ys,ds=[],[],[]
    for q in range(len(gold)):
        a,b=hits(q,'F'),hits(q,m)
        n=len(gold[q])
        # Nonshared candidates necessarily have zero hits by the other method.
        xs.append((len(a-pool[q,m])-len(b-pool[q,'F']))/n)
        ys.append((len(a&pool[q,m])-len(b&pool[q,'F']))/n)
        ds.append((len(a)-len(b))/n)
        assert isclose(xs[-1]+ys[-1],ds[-1],abs_tol=1e-12)
    series[m]=ds
    series[m+'_only']=xs
    series[m+'_both']=ys
bounds={}
for (m,seq),(low,high) in zip(series.items(),bootstrap(clusters,list(series.values()),REPS),strict=True):
    bounds[m]=[100*fsum(seq)/len(seq),100*low,100*high]
    if m in ('E12','P'):
        assert all(abs(a-b)<1e-9 for a,b in zip(bounds[m],ci['F-'+m])),(m,bounds[m],ci['F-'+m])
    print(m,bounds[m])
(BASE/'journal_intervals.json').write_text(json.dumps(bounds,indent=2),encoding='utf8')
