from pathlib import Path
from zipfile import ZipFile
from collections import Counter
from xml.etree import ElementTree as ET
from hashlib import sha256
import json,math

p=Path(__file__).resolve().parent
book=next((p.parent/"outputs/STARD-1543-V1").glob("*.xlsx"))
data={v["id"]:v for v in json.loads((p/"display.json").read_bytes())}
stats=json.loads((p.parent/"summary.json").read_bytes())
ns="{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
with ZipFile(book) as z:
    assert z.testzip() is None
    strings=[''.join(e.itertext()) for e in ET.fromstring(z.read("xl/sharedStrings.xml"))]
    sheets=[]; formula_count=0
    for i in range(1,5):
        root=ET.fromstring(z.read("xl/worksheets/sheet%d.xml"%i))
        if i>1:
            assert root.find(".//"+ns+"pane").get("state")=="frozen"
            assert ET.fromstring(z.read("xl/tables/table%d.xml"%(i-1))).find(ns+"autoFilter") is not None
        cells={}
        for row in root.find(ns+"sheetData"):
            assert float(row.get("ht",0))<410
            for c in row.findall(ns+"c"):
                raw=c.findtext(ns+"v")
                assert c.get("t")!="e",c.get("r")
                if c.find(ns+"f") is not None:
                    assert i==1 and raw is not None,c.get("r")
                    formula_count+=1
                if raw is None: continue
                if c.get("t")=="s": val=strings[int(raw)]
                elif c.get("t")=="str": val=raw
                else: val=float(raw)
                cells[c.get("r")]=val
        sheets.append(cells)
    m,q,r,a=sheets
    assert m["C27"]==1543 and abs(m["D27"]-1)<1e-12
    assert [int(m[f"C{i}"]) for i in range(19,27)]==[83,155,144,56,83,91,99,832]
    for i,k in enumerate(stats["k"],7):
        expected=stats["metrics"]["C"][str(k)]
        for col,key in zip("CDEFGHI",["full","part","zero","links","macro","avg_size","upper"]):
            assert math.isclose(m[col+str(i)],expected[key],abs_tol=1e-10),(i,col)
    qs=set()
    for j in range(2,1545):
        k=str(j)
        i=int(q["A"+k])
        assert i not in qs
        qs.add(i)
        v=data[i]
        assert q["C"+k]==v["q"] and q["D"+k]==len(v["ranks"])
        assert [q[col+k] for col in "EFGKLM"]==v["h"][2:]
        assert (q.get("N"+k) or 0)==v["depth"]
        missing=set()
        required=set()
        gained=set()
        for d,x,y,f,title in v["ranks"]:
            win=min(x or 99999,y or 99999)
            if not f and win>200: missing.add(d)
            if not x and not y: required.add(d)
            if not f and 50<win<=200: gained.add(d)
        for col,ids in zip("HIJ",[missing,required,gained]):
            value=q.get(col+k)
            got=set(map(int,value.split(" / "))) if value else set()
            assert got==ids
    assert qs==data.keys()
    truth={(i,d):(n,x,y,f) for i,v in data.items() for d,x,y,f,n in v["ranks"]}
    for j in range(2,2719):
        k=str(j)
        i,d=int(r["A"+k]),int(r["B"+k])
        assert (r["C"+k],r.get("D"+k,0),r.get("E"+k,0),r.get("H"+k,0))==truth.pop((i,d))
        assert r["J"+k]==data[i]["q"]
    assert not truth
    j=2
    for key in "CUORF":
        for depth,row in stats["metrics"][key].items():
            for col,label in zip("CDEFGHIJ",["avg_size","macro","micro","full","part","zero","links","upper"]):
                assert math.isclose(a[col+str(j)],row[label],abs_tol=1e-10)
            j+=1
    assert j==35
    print("OK",len(qs),"questions,",len(data),"IDs, 2717 reference pairs, 33 rows, 3 filters, cached formulas",formula_count)
    print(sha256(book.read_bytes()).hexdigest())
