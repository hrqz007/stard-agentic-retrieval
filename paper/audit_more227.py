"""Descriptive paired audit. No retrieval, model calls, or ranking changes.

python audit_more227.py [path to replay] [output directory]
P: issue-guided supplement. F: autonomous search. IDs are STARD qid/doc IDs.
"""
from pathlib import Path
from collections import Counter, defaultdict
from statistics import median
import csv, hashlib, json, sys

here=Path(__file__).resolve().parent
base=Path(sys.argv[1]) if len(sys.argv)>1 else here.parent/'reproduction/replay'
out=Path(sys.argv[2]) if len(sys.argv)>2 else Path.cwd()/'generated-227'
assert out.resolve()!=base.resolve() and base.resolve() not in out.resolve().parents
sums={s[66:]:s[:64] for s in (base/'SHA256SUMS').read_text('utf8').splitlines()}
def read(file):
    b=(base/file).read_bytes()
    assert hashlib.sha256(b).hexdigest()==sums[file],file
    return b.decode('utf-8-sig').splitlines()
def data(file):
    return map(json.loads,read(file))
def table(name):
    return {(int(v['qid']),v['method']):v for v in csv.DictReader(read('tables/'+name+'.csv'))}
g={x['qid']:set(x['positive_ids']) for x in data('evaluation/index.jsonl')}
pred={(x['qid'],x['method']):x['ordered_doc_ids'] for x in data('predictions.jsonl')}
tr={(x['qid'],x['method']):x['trace'] for x in data('traces.jsonl')}
ori,per=table('origins'),table('per_query')
assert len(g)==1543 and sum(map(len,g.values()))==2717 and len(pred)==9258 and len(tr)==4629
read('prompts/free.json')
read('prompts/evidence.json')
for x in data('baselines.jsonl'):
    q,s=x['qid'],x['seed']
    assert pred[q,'E12P']==list(dict.fromkeys(s['e7'][:5]+pred[q,'E12']))[:10]
    assert set(pred[q,'R'])==set(pred[q,'E12P'])

outcomes=['提高','持平','下降']
details=[]
summary=[]
occurrences=[]
format_ids=lambda ids:'、'.join('D'+str(d) for d in sorted(ids)) or '无'
def status(ids,rank,d):
    return str(rank.index(d)+1) if d in rank else ('落选' if d in ids else '未检出')

for q in sorted(g):
    seen=defaultdict(list)
    pools={}
    hits={}
    for m in ('P','F'):
        initial=pred[q,'E12P'] if m=='P' else []
        ids=set(initial)
        events=[e for e in tr[q,m]['events'] if 'ids' in e]
        for i,e in enumerate(events,1):
            ids.update(e['ids'])
            if m=='F':
                for r,d in enumerate(e['ids'],1):
                    if d in g[q]:seen[d].append((i,r))
        ranking=pred[q,m]
        assert len(ranking)==len(set(ranking))==10 and set(ranking)<=ids
        pools[m]=g[q]&ids
        hits[m]=g[q]&set(ranking)
        o=ori[q,m]
        assert (len(ids),len(pools[m]),len(pools[m]-hits[m]))==tuple(int(o[k]) for k in ('candidates','pool_gold','seen_not_selected'))
        assert len(hits[m])==int(per[q,m]['matches10'])
        assert abs(len(hits[m])/len(g[q])-float(per[q,m]['recall10']))<1e-10
    p,f=pools['P'],pools['F']
    if len(f)<=len(p):continue
    x,y=hits['P'],hits['F']
    change=len(y)-len(x)
    group=outcomes[0 if change>0 else 1 if not change else 2]
    # A new hit can be unique to F's candidates or a re-selected common label.
    new=f-p
    extra=y-p
    back=(y&p)-x
    miss=x-f
    out10=(x&f)-y
    assert ((y-x)==extra|back and (x-y)==miss|out10 and
            change==len(extra)+len(back)-len(miss)-len(out10))
    assert len(g[q])<=10 and len({d for d in f if seen[d]})==len(f)
    if change>0:
        pattern='含新增检出命中' if extra else '仅共有法条入选改善'
    elif change==0:
        pattern='等量换入换出' if x!=y else '均未命中' if not x else '非空命中集合相同'
    else:
        pattern='检索与排序均有损失' if miss and out10 else '原命中未检出' if miss else '原命中检出后落选'
    summary.append({'题号':q,'结果':group,'类型':pattern,'标注数':len(g[q]),
        '补检候选总数':int(ori[q,'P']['candidates']),'自主候选总数':int(ori[q,'F']['candidates']),
        '补检检出数':len(p),'自主检出数':len(f),'补检前十命中':len(x),'自主前十命中':len(y),
        '命中净变化':change,'自主独有标注':len(new),'自主独有命中':len(extra),
        '共有法条新增命中':len(back),'原命中未检出':len(miss),'原命中检出后落选':len(out10),
        '自主独有标注ID':format_ids(new),'自主独有命中ID':format_ids(extra),
        '共有新增命中ID':format_ids(back),'原命中未检出ID':format_ids(miss),'原命中检出后落选ID':format_ids(out10)})
    for d in sorted(g[q]):
        pos=seen[d]
        best=min((r for _,r in pos),default=None)
        if d in new:occurrences.append((q,d,group,best,d in y))
        details.append({'题号':q,'结果':group,'标注法条ID':d,
            '补检最终名次或状态':status(p,pred[q,'P'],d),'自主最终名次或状态':status(f,pred[q,'F'],d),
            '自主各轮原始名次':'、'.join(f'第{i}轮第{r}位' for i,r in pos) or '未检出',
            '是否自主独有候选':'是' if d in new else '否',
            '命中变化':int(d in y)-int(d in x)})
assert len(summary)==227 and len(details)==575
for k in outcomes:
    sel=[r for r in summary if r['结果']==k]
    print(k,len(sel),Counter(v['类型'] for v in sel))
    print('new / gain / recovered / absent / dropped / net',
          [sum(r[col] for r in sel) for col in ('自主独有标注','自主独有命中','共有法条新增命中','原命中未检出','原命中检出后落选','命中净变化')])
    print('median F candidates',median(v['自主候选总数'] for v in sel))
assert Counter(r['结果'] for r in summary)==Counter(提高=162,持平=56,下降=9)
assert {r['题号'] for r in summary if r['类型']=='等量换入换出'}=={1157}
assert {r['题号'] for r in summary if r['类型']=='原命中未检出'}=={239}
assert {r['题号'] for r in summary if r['类型']=='检索与排序均有损失'}=={815}
assert {r['题号'] for r in summary if r['类型']=='原命中检出后落选'}=={33,75,207,816,891,1146,1147}
counts=Counter((1 if best<=10 else 2 if best<=30 else 3,outcome) for _,_,_,best,outcome in occurrences)
assert counts=={(1,True):105,(1,False):23,(2,True):52,(2,False):38,(3,True):31,(3,False):37}
print('new marks by best within-query rank: 1-10 / 11-30 / 31+',counts)
print('no gain; new marks that fell out despite one top-10 retrieval:',
      sum(not hit and k!='提高' and rank<=10 for _,_,k,rank,hit in occurrences))
assert not any(r['标注数']>9 for r in summary)
out.mkdir(exist_ok=False,parents=True)
for file,arr in [('逐题分解-227.csv',summary),('逐条去向-575.csv',details)]:
    with (out/file).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=arr[0].keys())
        w.writeheader()
        w.writerows(arr)
    with (out/file).open(encoding='utf-8-sig',newline='') as f:
        assert len(list(csv.DictReader(f)))==len(arr)
