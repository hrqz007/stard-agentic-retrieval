"""Archive-only cross-check: per-question weights, paired hits, temporal order and trigger groups."""
from pathlib import Path
from collections import Counter
from statistics import fmean
from math import isclose
import json,gzip
base=Path(__file__).resolve().parent
src=base.parent/'experiments'
d=base.parent/'reproduction/replay'
def rows(path):
    with (d/path).open(encoding='utf8') as stream:
        for line in stream:yield json.loads(line)
g={r['qid']:set(r['positive_ids']) for r in rows('evaluation/index.jsonl')}
pred={(r['qid'],r['method']):set(r['ordered_doc_ids']) for r in rows('predictions.jsonl')}
pools={(r['qid'],'E12'):set(r['seed']['e6']+r['seed']['e7']) for r in rows('baselines.jsonl')}
s={}
for v in rows('traces.jsonl'):
    i,m=v['qid'],v['method']
    if m not in ('P','F'):continue
    s[i,m]=[e for e in v['trace']['events'] if 'ids' in e]
    pools[i,m]=set(pred[i,'E12P'] if m=='P' else []).union(*(e['ids'] for e in s[i,m]))
def h(i,m):return g[i]&pred[i,m]
def f(x):return ('%.2f'%x).replace('-','−')
def sign(x):return ('+' if x>0 else '')+f(x)
p=json.loads((src/'stard_paired_analysis_20261214/analysis/summaries.json').read_text('utf8'))
raw=json.loads(gzip.decompress((src/'stard_failure_1543_20261214/build/tables.json.gz').read_bytes()))
b=json.loads((base/'journal_intervals.json').read_text('utf8'))
ref={q:{d for d,r,t,_ in record if 0<r<=200 or 0<t<=200} for q,_,_,_,_,record in raw['cases']}
assert len(g)==1543 and sum(map(len,g.values()))==2717
ms=['E12','P','F']
assert all(len(pred[i,m])==10 and pred[i,m]<=pools[i,m] for i in g for m in ms)
assert [max(len(g[i]&pools[i,m]) for i in g) for m in ms]==[8,9,9]
assert [f(fmean(len(pools[i,m]) for i in g)) for m in ms]==['13.82','40.42','117.66']
bins=[[0]*4 for _ in range(4)]
for q,_,_,_,_,labels in raw['cases']:
    assert g[q]=={d for d,*_ in labels}
    for doc,x,y,z in labels:
        rank=min([j for j in (x,y) if j>0] or [10**8])
        idx=0 if rank<=50 else 1 if rank<=200 else 2 if rank<10**8 else 3
        for c,v in enumerate([1]+[int(doc in pred[q,m]) for m in ms]):bins[idx][c]+=v
assert bins==[[p['pairs'][key].get(k,0) for k in ['labels',*ms]] for key in ['C50','51-200','201+','none']]
print('rank bins',bins)
M={}
t5=[['对照方法','检出情况','新增','减少','贡献','95% 置信区间']]
for m,lab in [('P','选择性补检'),('E12','固定检索')]:
    def state(i,doc,a):return int(doc in pools[i,a])+int(doc in pred[i,a])
    z=Counter((state(i,doc,m),state(i,doc,'F')) for i in g for doc in g[i])
    M[m]=[[z[i,j] for j in range(3)] for i in range(3)]
    print(m,M[m])
    def mean(kind):
        def v(i,a):
            other=m if a=='F' else 'F'
            subset={'only':g[i]-pools[i,other],'both':g[i]&pools[i,other],
                    'inside':ref[i],'outside':g[i]-ref[i],'miss':g[i]-pools[i,other],
                    'shared_miss':g[i]&pools[i,other],'loss':g[i]}[kind]
            data=pools[i,a]-pred[i,a] if kind in ('miss','shared_miss','loss') else pred[i,a]
            return len(data&subset)
        return 100*fmean((v(i,'F')-v(i,m))/len(g[i]) for i in g)
    for idx,(cat,label) in enumerate([('only','仅一方'),('both','双方')]):
        a,lo,hi=b[m+'_'+cat]
        assert isclose(a,mean(cat),abs_tol=1e-10)
        t5.append([lab,label,str(z[idx,2]),str(z[2,idx]),sign(a),'['+f(lo)+', '+f(hi)+']'])
    assert isclose(mean('miss')+mean('shared_miss'),mean('loss'),abs_tol=1e-10)
    assert isclose(mean('only')+mean('both'),b[m][0],abs_tol=1e-10)
    for loc in ['inside','outside']:
        assert isclose(mean(loc),p['ci_pp']['F-'+m+':'+loc+'200'][0],abs_tol=1e-9)
    print(m,'inside/outside',mean('inside'),mean('outside'),'loss',mean('loss'),mean('miss'),mean('shared_miss'),100*mean('miss')/mean('loss'))
    if m=='P':
        assert [f(mean(k)) for k in ['miss','shared_miss','loss']]==['2.32','0.91','3.24']
        assert [z[0,2],z[1,2],z[2,2],z[2,0],z[2,1]]==[194,17,1864,74,45]
tools=Counter()
steps=Counter()
for i in g:
    left=h(i,'F')-ref[i]
    for j,e in enumerate(s[i,'F'],1):
        new=left&set(e['ids'])
        tools[e['op']]+=len(new)
        steps[j]+=len(new)
        left-=new
    assert not left
assert tools['keywords']==319 and sum(tools.values())==367
assert all(n==p['steps'][str(j)]['external'] for j,n in steps.items())
print(tools,steps)
t6=[['初始列表','题数','补检题数','补检率','提高','不变','降低']]
tr={i for i in g if s[i,'P']}
miss={i for i in g if h(i,'E12P')!=g[i]}
assert len(tr)==1099 and len(miss)==540 and len(tr&miss)==456
for grp,l in [(miss,'有遗漏'),(set(g)-miss,'已查全'),(set(g),'合计')]:
    cnt=Counter((len(h(i,'P'))>len(h(i,'E12P')))-(len(h(i,'P'))<len(h(i,'E12P'))) for i in tr&grp)
    t6.append([l,f'{len(grp):,}',f'{len(grp&tr):,}',f(100*len(grp&tr)/len(grp))+'%',*[str(cnt[j]) for j in [1,0,-1]]])
n=Counter()
for i in tr&miss:
    n['notfound' if not (g[i]-pred[i,'E12P'])&pools[i,'P'] else
      'notranked' if not h(i,'P')-h(i,'E12P') else
      'offset' if len(h(i,'P'))<=len(h(i,'E12P')) else 'up']+=1
assert n=={'notfound':314,'notranked':37,'offset':3,'up':102}
print(n,t5,t6,sep='\n')
(base/'06_data.json').write_text(json.dumps(dict(matrix=M,bins=bins,tables={5:t5,6:t6}),ensure_ascii=False,indent=1),encoding='utf8')
