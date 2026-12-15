"""Secondary diagnostics: quality of the first signal and effects of invalid aliases."""
from collections import Counter,defaultdict
from statistics import mean
from assessment import load,pack,seal,P,K

def main():
    cases=load()
    first=defaultdict(Counter)
    legs=defaultdict(Counter)
    for v in cases:
        prev=v["hit"][10]
        h=v["hit"]
        s=first[v["records"][10]["flag"]]
        s["n"]+=1
        s["initial_nonempty"]+=int(bool(prev))
        s["initial_complete"]+=int(prev==v["gold"])
        s["increase_20"]+=int(len(h[20])>len(prev))
        s["opportunity"]+=int(any(len(h[k])>len(prev) for k in K[1:]))
        s["increase_50"]+=int(len(h[50])>len(prev))
        s["decrease_50"]+=int(len(h[50])<len(prev))
        s["net_50"]+=(len(h[50])-len(prev))/len(v["gold"])
        last=v["depth"]["Agent"]
        for k in K:
            if k>last:
                break
            flag=v["records"][k]["flag"]
            if k==50:
                legs["final"][flag]+=1
            if k==last:
                continue
            j=K[K.index(k)+1]
            key="invalid" if flag=="INVALID" else "model"
            leg=legs[key]
            leg["n"]+=1
            leg["gain"]+=int(len(h[j])>len(h[k]))
            leg["loss"]+=int(len(h[j])<len(h[k]))
            leg["net"]+=(len(h[j])-len(h[k]))/len(v["gold"])
    for key,v in first.items():
        v["net_50"]=round(v["net_50"]/v["n"],9)
    result=dict(initial=first,expanded=legs)
    seal(P/"signals.json",pack(result))
    print(result)
if __name__=="__main__":
    main()
