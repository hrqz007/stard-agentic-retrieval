"""Explain rejects without accepting them, sending another request or reopening scores."""
from paired import *
from collections import Counter
import unicodedata,re
def diagnose(v,db):
    def flat(s):
        return "".join(c for c in unicodedata.normalize("NFKC",s) if not(c.isspace() or unicodedata.category(c)[0]=="P"))
    out=[]
    for x in v["log"]:
        err=x["error"]
        if not err:
            continue
        issue=err
        m=re.fullmatch(r"row (\d+): copy 4-60 contiguous characters from the cited text exactly",err)
        if m:
            rec=read(ROOT/"calls"/(x["slot"]+"_"+str(v["i"])+".json"))
            state,r,text,q=normalize_action(rec["raw"])[0]["rows"][int(m.group(1))-1]
            limit=v["initial"] if x["stage"]=="check" else len(v["mapping"])
            docs={j:db.articles[k][1] for j,k in enumerate(v["mapping"][:limit],101)}
            if r not in docs:
                issue="unknown_reference"
            elif not isinstance(text,str) or len(text.strip())<4:
                issue="invalid_length"
            elif text in docs[r]:
                assert len(text)>60
                issue="verbatim_over_limit"
            elif text in "".join(x+"\0" for x in docs.values()):
                issue="different_reference"
            elif flat(text) in flat(docs[r]):
                issue="punctuation_or_space"
            else:
                issue="non_verbatim"
        if err.startswith("exactly count"):
            rec=read(ROOT/"calls"/(x["slot"]+"_"+str(v["i"])+".json"))
            refs=normalize_action(rec["raw"])[0]["refs"]
            if len(refs)!=min(len(v["mapping"]),10):
                issue="wrong_count"
            elif any(type(k)!=int or not 101<=k<101+len(v["mapping"]) for k in refs):
                issue="unknown_reference"
            elif len(set(refs))!=len(refs):
                issue="duplicate"
            else:
                issue="empty_document"
        out.append([x["stage"],issue])
    return out

def collect():
    db=SafeLibrary()
    results={}
    for stem in ("P",*ARMS):
        for i in IDS:
            f=ROOT/f"{stem}_{i}.json"
            if f.exists():
                v=read(f)
                d=diagnose(v,db)
                if d:
                    results[f"{stem}_{i}"]=dict(errors=d,accepted=v.get("status")=="ok" if "status" in v else bool(v["plan"]))
    print(now(),results)
    return results
if __name__=="__main__":
    results=collect()
    if (ROOT/"sealed.json").exists():
        result=dict(seal=sha(ROOT/"sealed.json"),diagnostic=sha(ROOT/"reject17.py"),events=results)
        if not (ROOT/"rejects.json").exists():
            save(ROOT/"rejects.json",result)
        assert result==read(ROOT/"rejects.json")
