"""Audit the chapter directly from the archived labels, rankings, candidate IDs and paired statistics."""
import csv
from collections import Counter
from pathlib import Path
from math import fsum,isclose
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


clu={r['qid']:r['group'] for r in rows('evaluation/index.jsonl')}
raw=json.loads(gzip.decompress((src/'stard_failure_1543_20261214/build/tables.json.gz').read_bytes()))
ref={q:{d for d,r,s,t in record if 0<r<=200 or 0<s<=200} for q,_,_,_,_,record in raw['cases']}
def h(i,m,k=10):return g[i]&set(pred[i,m][:k])
def r(i,m,k=10):return len(h(i,m,k))/len(g[i])
def u(i,m):return min(10,len(g[i]&pools[i,m]))/len(g[i])

def close(x,y):
    assert abs(x-y)<2e-8,(x,y)
def score(ids,m,k=10):
    return 100*fmean(r(i,m,k) for i in ids)
def ceiling(ids,m):
    return 100*fmean(u(i,m) for i in ids)
def fmt(x):
    return ('%.2f'%x).replace('-','−')
def sign(x):
    return ('+' if x>0 else '')+fmt(x)
def interval(v):
    return f'[{fmt(v[1])}, {fmt(v[2])}]'
def delta(ids,m):
    return score(ids,'F')-score(ids,m)
members={'全部问题':list(g),'覆盖不足':[i for i in g if ref[i]!=g[i]],'覆盖完整':[i for i in g if ref[i]==g[i]]}
assert [len(x) for x in members.values()]==[1543,521,1022]
assert len(set(clu.values()))==1536
assert len(g)==1543 and sum(map(len,g.values()))==2717
for j in ('R','E12','P','F','E12P'):
    assert all(len(pred[i,j])==len(set(pred[i,j]))==10 for i in g)
assert all(set(pred[i,'R'])==set(pred[i,'E12P']) for i in g)
for j in ('E12','P','F'):
    assert all(set(pred[i,j])<=pools[i,j] for i in g)
    print(j,'ceiling,loss,mean candidates:',round(ceiling(g,j),5),round(ceiling(g,j)-score(g,j),5),round(fmean(len(pools[i,j]) for i in g),3))
curves={m:[score(g,m,k) for k in range(1,11)] for m in ('F','P','E12')}
tables={}
t=[['检索方法或处理步骤','R@5（%）','R@10（%）','命中标注对数','查全题数']]
for m,lab in [('E12','固定检索'),('P','选择性补检'),('F','自主检索'),('E1','原始问题检索'),('E3','原始与改写查询合并排名'),('E4','基础候选集重排'),('E6','增加每次取回的条数'),('E7','补充检索词'),('E12P','补检前的初始列表'),('R','仅重排')]:
    a,b,num,_,full=p['original'][m]
    if m not in ('E3','E4','E6','E7'):
        close(a*100,score(g,m,5))
        close(b*100,score(g,m))
        assert num==sum(len(h(i,m)) for i in g) and full==sum(h(i,m)==g[i] for i in g)
    t.append([lab,fmt(100*a),fmt(100*b),f'{num:,}',f'{full:,}'])
tables[1]=t
pairs=list(csv.DictReader((d/'tables/paired.csv').open(encoding='utf-8-sig')))
t=[['比较（前者减后者）','差值','95% 置信区间','提高','持平','降低']]
for lab,x,y in [('自主检索与选择性补检','F','P'),('自主检索与固定检索','F','E12'),('选择性补检与固定检索','P','E12'),('选择性补检与初始列表','P','E12P')]:
    a=next(t for t in pairs if t['left']==x and t['right']==y and t['k']=='10')
    vals=[100*float(a[key]) for key in ('delta','lower','upper')]
    close(vals[0],score(g,x)-score(g,y))
    counts=Counter((r(i,x)>r(i,y))-(r(i,x)<r(i,y)) for i in g)
    ns=[counts[i] for i in (1,0,-1)]
    assert ns==[int(a[key]) for key in ('wins','ties','losses')]
    t.append([lab,sign(vals[0]),interval(vals),*[f'{n:,}' for n in ns]])
tables[2]=t
decomp={}
for m in ('P','E12'):
    decomp[m]=[]
    for idx,suf in zip(members.values(),('' ,':200gap',':200all')):
        du=ceiling(idx,'F')-ceiling(idx,m)
        dl=ceiling(idx,'F')-score(idx,'F')-(ceiling(idx,m)-score(idx,m))
        val=p['ci_pp']['F-'+m+suf]
        close(du-dl,delta(idx,m));close(val[0],delta(idx,m))
        decomp[m].append([du,dl,*val])
    close(decomp[m][1][2]-decomp[m][2][2],p['ci_pp']['F-'+m+':coverage_contrast'][0])
t=[['初始覆盖情况','题数','固定检索','选择性补检','自主检索','差值','95% 置信区间']]
for j,(lab,ids) in enumerate(members.items()):
    stats=decomp['P'][j][2:]
    t.append([lab,f'{len(ids):,}',*[fmt(score(ids,m)) for m in ('E12','P','F')],sign(stats[0]),interval(stats)])
tables[3]=t
t=[['参照排名','不足组题数','完整组题数','不足组','完整组','不足组','完整组']]
for k in (50,100,200,500,1000):
    allq={q for q,_,_,_,_,a in raw['cases'] if g[q]<={i for i,x,y,z in a if 0<x<=k or 0<y<=k or 0<z<=10}}
    gap=set(g)-allq
    assert len(allq)==p['strata'][str(k)+'all']['n']
    if k==200:assert allq==set(members['覆盖完整'])
    t.append([f'前 {k:,} 名',f'{len(gap):,}',f'{len(allq):,}',*[sign(delta(sub,m)) for m in ('P','E12') for sub in (gap,allq)]])
tables[4]=t
more=[i for i in g if len(g[i]&pools[i,'F'])>len(g[i]&pools[i,'P'])]
lower=[i for i in more if r(i,'F')<r(i,'P')]
same=[i for i in more if r(i,'F')==r(i,'P')]
assert (len(more),len(lower),len(same),sum(h(i,'P')<=pools[i,'F'] for i in lower))==(227,9,56,7)
for sub,n,a in [(g,296,194),(lower+same,81,1)]:
    assert sum(len((g[i]&pools[i,'F'])-pools[i,'P']) for i in sub)==n
    assert sum(len(h(i,'F')-pools[i,'P']) for i in sub)==a
assert [sum(h(i,m)==g[i] and h(i,other)!=g[i] for i in g) for m,other in [('F','P'),('P','F')]]==[130,69]
assert [sum(bool(h(i,m,1)) for i in g) for m in ('P','F')]==[1017,1006]
assert max(len(pools[i,'F']) for i in g)==200 and sum(len(pools[i,'F'])==200 for i in g)==135
assert len(allq-set(members['覆盖完整']))==139 and set(members['覆盖完整'])<=allq
top1000=100*fmean(min(10,len({d for d,x,y,z in labs if 0<x<=1000 or 0<y<=1000}))/len(g[q]) for q,_,_,_,_,labs in raw['cases'])
assert fmt(top1000)=='83.38'
contrib=[]
for name in ('覆盖不足','覆盖完整'):
    ids=members[name]
    contrib.append(delta(ids,'P')*len(ids)/len(g))
    print(name,'upper(P)',ceiling(ids,'P'))
    for multiple in (False,True):
        x=[i for i in ids if (len(g[i])>1)==multiple]
        print('multi' if multiple else 'single',len(x),fmt(delta(x,'P')))
close(sum(contrib),delta(g,'P'))
print('weighted',contrib)
print('upper and loss',decomp)
for key,value in tables.items():
    print(key,value)
(base/'05_audit.json').write_text(json.dumps(dict(curves=curves,breakdown=decomp,tables=tables,weighted=contrib),ensure_ascii=False,indent=2),encoding='utf-8')
