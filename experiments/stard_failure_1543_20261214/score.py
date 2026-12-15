"""Stage 1B. Join frozen label-free rankings to the immutable all-question reference."""
from collections import Counter,defaultdict
from rank_replay import P,G,LOCK,pin,records,now,dump,save,sha,json,gzip
from paired import paired
from math import fsum

SEAL="7b7d068721c5594d54647ea3d0624ea5452b2a547cf1ea24ebdeb2830dd8f6b9"
ALL=55348
K=(10,20,50,100,200,500,1000,ALL)

def state(h,m):
    return 'zero' if not h else 'full' if h==m else 'part'

def tag(h,m):
    if h[50]==m: return 'A'
    if h[100]==m: return 'B'
    if h[200]==m: return 'C'
    return 'D' if h[200] else 'E'

def code(h,m):
    if h[200]==m: return 'covered'
    if h[500]==m: return 'to500'
    if h[1000]==m: return 'to1000'
    if h[ALL]==m: return 'farther'
    return 'no_term_any' if h[ALL]==0 else 'no_term_some'

def stat(x,total):
    n=len(x)
    return dict(avg_size=sum(s for m,h,s in x)/n,links=sum(h for m,h,s in x),
        macro=fsum(h/m for m,h,s in x)/n,micro=sum(h for m,h,s in x)/total,
        upper=fsum(min(h,10)/m for m,h,s in x)/n,full=sum(h==m for m,h,s in x),
        part=sum(0<h<m for m,h,s in x),zero=sum(not h for m,h,s in x))

def check():
    lock=pin()
    assert sha(P/"replay_receipt.json")==SEAL
    replay=json.loads((P/"replay_receipt.json").read_bytes())
    assert replay["checked"]==3086 and not replay["discrepancies"]
    assert sha(P/"tail.jsonl.gz")==replay["tail"]
    assert sha(P/"prefix_receipt.json")==replay["prefix_receipt"]
    pref=json.loads((P/"prefix_receipt.json").read_bytes())
    assert sha(P/"prefix.jsonl")==pref["prefix"] and pref["code"]==sha(P/"rank_replay.py")
    assert sha(G/"release/dataset.jsonl")==lock["source"][G.name+"/release/dataset.jsonl"]
    return pref

def main():
    pref=check()
    cfg=dict(phase="A",stamp=now(),lock=LOCK,replay=SEAL,
             code={n:sha(P/n) for n in ["paired.py","score.py"]})
    save("score_lock.json",cfg)
    print("score:",cfg["stamp"],sha(P/"score_lock.json"),flush=True)
    gold={d["qid"]:d for d in records(G/"release/dataset.jsonl")}
    total=sum(len(z["doc_ids"]) for z in gold.values())
    assert len(gold)==1543 and total==2717
    hist=defaultdict(Counter)
    metrics={key:defaultdict(list) for key in ("O","R","U","C","F")}
    sources=defaultdict(Counter)
    bygroup=defaultdict(Counter)
    tails=defaultdict(Counter)
    panels=[]
    diffs=[]
    texts=[]
    seen=set()
    maxm=0
    with gzip.open(P/"tail.jsonl.gz","rt") as tail,(P/"cases.jsonl").open("x") as cf,(P/"targets.jsonl").open("x") as tf:
        for row,(i,aa,bb) in zip(records(P/"prefix.jsonl"),map(json.loads,tail),strict=True):
            assert row["i"]==i and i not in seen
            seen.add(i)
            item=gold[i]
            texts.append(item["question"])
            labels=item["doc_ids"]
            g=set(labels)
            m=len(g)
            assert m==len(labels)>0
            maxm=max(maxm,m)
            hist["m"][m]+=1
            f=row["f"]
            a,b=row["a"]+aa,row["b"]+bb
            pos=[{d:r for r,d in enumerate(lst,1) if d in g} for lst in (a,b,f)]
            metrics["F"][10].append((m,len(pos[2]),len(f)))
            prev=set()
            hits={}
            sizes=[]
            for k in K:
                left,right=set(a[:k]),set(b[:k])
                assert len(left)==min(len(a),k) and len(right)==min(len(b),k)
                union=left|right
                pool=union|set(f)
                assert prev<=pool
                prev=pool
                lo,ro=g&left,g&right
                add=(g&pool)-(g&union)
                sources[k].update(dict(both=len(lo&ro),only_o=len(lo-ro),only_r=len(ro-lo),
                                      f_extra=len(add),f_extra_q=bool(add),absent=len(g-pool)))
                for key,vals in (("O",left),("R",right),("U",union),("C",pool)):
                    metrics[key][k].append((m,len(g&vals),len(vals)))
                hits[k]=g&pool
                sizes.append(len(pool))
            h={k:len(v) for k,v in hits.items()}
            c,t=tag(h,m),code(h,m)
            hist["classes"][c]+=1
            hist["tails"][t]+=1
            hist["transitions"][state(h[50],m)+"_"+state(h[200],m)]+=1
            hist["dynamics"]["gain" if h[200]>h[50] else "same"]+=1
            diffs.append((h[200]-h[50])/m)
            bygroup[c].update(dict(n=1,missing50=m-h[50],gain=h[200]-h[50],missing200=m-h[200],
                gainq=h[200]>h[50],fromzero=not h[50],no_term=m-h[ALL],unreachableq=h[ALL]<m))
            tails[t].update(dict(n=1,missing200=m-h[200],no_term=m-h[ALL],coexist=h[200]<h[ALL]<m,
                zero200=not h[200],gained=h[ALL]-h[200]))
            ranks=[]
            for d,name in zip(labels,item["doc_names"],strict=True):
                x,y,fused=(tab.get(d,0) for tab in pos)
                best=min([v for v in (x,y) if v] or [0])
                band=next((v for v in [10,50,100,200,500,1000,ALL] if best and best<=v),0)
                hist["rankband"][band]+=1
                hist["rank200"][band if band in (10,50,100,200) else "out"]+=1
                first=next((k for k in K if d in hits[k]),0)
                hist["first_pool"][first]+=1
                tf.write(dump(dict(qid=i,doc=d,title=name,original=x,rewrite=y,fusion10=fused,
                                   best=best,first_at=first,group=c,tail=t)))
                ranks.append([d,x,y,fused])
            threshold=max(min([r for r in (x,y) if r] or [ALL+1]) if not f10 else 1 for d,x,y,f10 in ranks)
            if threshold>ALL: threshold=0
            cf.write(dump(dict(qid=i,question=item["question"],doc_ids=labels,group=c,tail=t,m=m,h=h,sizes=sizes,
                missing50=sorted(g-hits[50]),added100=sorted(hits[100]-hits[50]),added200=sorted(hits[200]-hits[100]),
                missing200=sorted(g-hits[200]),missing_all=sorted(g-hits[ALL]),depth_needed=threshold)))
            panels.append([i,c,t,[h[k] for k in K],threshold,ranks])
    assert seen==gold.keys()
    summary={key:{k:stat(lst,total) for k,lst in grouped.items()} for key,grouped in metrics.items()}
    pairs=paired(texts,diffs)
    assert abs(pairs["delta"]-summary["C"][200]["macro"]+summary["C"][50]["macro"])<1e-12
    report=dict(n=len(gold),links=total,metrics=summary,hist=hist,sources=sources,bygroup=bygroup,tail=tails,
        ci=pairs,rewrites=pref["rewrite"],k=K,maxm=maxm,short=pref["lengths"])
    save("summary.json",report)
    # Compact numeric hand-off; the reader joins titles from the existing local copy.
    with (P/"tables.json.gz").open("xb") as raw,gzip.GzipFile(fileobj=raw,mode="wb",mtime=0) as f:
        f.write(dump(dict(cases=panels,summary=report)).encode())
    outputs={}
    for name in ["cases.jsonl","targets.jsonl","summary.json","tables.json.gz","score_lock.json"]:
        p=P/name
        outputs[name]=sha(p)
        p.chmod(0o444)
    save("score_receipt.json",dict(files=outputs,completed=now(),bytes=(P/"tables.json.gz").stat().st_size))
    print("RESULT",dump(dict(C=summary["C"],hist=hist,bygroup=bygroup,tails=tails,ci=pairs)))
    print("receipt",sha(P/"score_receipt.json"),outputs["tables.json.gz"],(P/"tables.json.gz").stat().st_size)

if __name__=="__main__":
    main()
