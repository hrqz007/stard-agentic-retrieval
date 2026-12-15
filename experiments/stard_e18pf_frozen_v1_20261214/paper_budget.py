"""Offline fee arithmetic and archive checks only. Do not execute the study."""
from decimal import Decimal as D
import sys
import freeze as v

RR="stard_e18r_rerank15_20261214"
REC="stard_recovery_1543_20261214"
GAP="stard_gap_1543_20261214"
archive={
    v.DATA:(v.PINS[v.DATA],["prefix.jsonl","cases.jsonl"]),
    REC:("8c37b1d01a236565b41061a11c05a2b0a16159e7659a5792867101ecc7b0274e",["search.jsonl","predictions.jsonl"]),
    GAP:("e9312160ee08d12fda5dc174f742bbd86e46d9680cd57cb735ba0494c6f5d80d",["predictions.jsonl"]),
    v.SEED:(v.PINS[v.SEED],["lists.jsonl","protected.jsonl"]),
    v.CLIENT:(v.PINS[v.CLIENT],["sealed.jsonl"]),
    RR:("5a65929b060f1a802cbdd68b001be995322b069bc45b0b8c6751a5ee3bf26076",["ablate.py","run_r.py","score_r.py","review_r.py","protocol.md","sealed.json","lock.json"])
}
def main():
    assert __debug__ and len(sys.argv)==2 and sys.argv[1] in ("record","check")
    assert v.sha(v.R/"frozen.json")=="b093f6bc49dcda124bce7c49c6e59742941ae2e5bc018d0fdf2969d7cab27c2d"
    assert v.sha(v.R/"budget.json")=="2e29201509ea3804fa0c8fad4d60e249ed0b0a05d5a7dad96e96e11ba57dfe06"
    v.create=sys.argv[1]=="record"
    v.ids=v.read(v.R/"frozen.json")["pilot"]
    v.files,v.copies={},[]
    for d,(h,names) in archive.items():
        name="BASELINE.sha256" if d==v.DATA else "FINAL.sha256"
        v.pin(d,name,h)
        members={n:t for t,n in (line.split(maxsplit=1) for line in (v.B/d/name).read_text().splitlines())}
        for n in names:
            v.pin(d,n,members[n],d==RR and n.endswith((".py",".md")))
            if n.endswith(".jsonl"):
                assert len((v.B/d/n).read_bytes().splitlines())==1543
    assert v.read(v.B/RR/"lock.json")["config"]["ids"]==v.ids
    b=v.read(v.R/"budget.json")
    paid=dict(b["pilot"],R=v.price(RR,"R"),H=v.price(v.P,"H"),A=v.price(v.F,"A"))
    unit={k:D(x["peak_cny"])/D(30) for k,x in paid.items()}
    spent=D(b["prior_cny"])
    def price(N):
        cost={k:n*N for k,n in unit.items()}
        p=cost["planning"]+cost["P"]
        three=p+cost["F"]+cost["R"]
        assert abs(p+cost["F"]-D(b["all_new_offpeak" if N==1543 else "reuse_15_offpeak"]["combined"]))<D("0.000001")
        def money(val): return str(val.quantize(D("0.000001")))
        return {k:money(z) for k,z in dict(P=p,F=cost["F"],R_increment=cost["R"],
            P_included_planning=cost["planning"],PF=p+cost["F"],PR=p+cost["R"],recommended=three,
            cumulative=three+spent,gap=three+spent-200,forecast_20pct=three*D("1.2"),
            cumulative_20pct=three*D("1.2")+spent,optional_A=cost["A"],optional_H=cost["H"],
            all_five=three+cost["A"]+cost["H"]).items()}
    report=dict(date="2026-12-14",currency="CNY",price_basis="off-peak only",source=b["source"],
        pilot_calls={k:t["calls"] for k,t in paid.items()},
        off_peak_pilot_cny={k:str(D(t["peak_cny"])/2) for k,t in paid.items()},
        historical=b["prior_cny"],available=b["available_cny"],new_1543=price(1543),reuse_15=price(1528),
        supplementary_snapshots=v.copies,archive=v.files,execution_authorized=False)
    v.commit(v.R/"paper_budget.json",report)
    print(report["new_1543"],report["reuse_15"])

if __name__=="__main__":
    main()
