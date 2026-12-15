"""No paid client. Fake tool results, fake questions and scripted JSON replies only."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import export
import record
import replay
import vault
from metrics import score
from schema import load,pack,validate,baselines,sha

SECRET="NEVER_EXPORT_TEST_STRING"
SEED=dict(bm25=[9,1],e6=list(range(9)),e7=list(range(10)),
          strict6=list(range(10)),strict7=list(range(10)))
KEYS=[f"D{k:03d}" for k in range(1,11)]


class DummyDB:
    articles={i:("title",SECRET+".") for i in range(50)}

    def search(self,text):
        # First hit is already in seed. P sees 11 new entries, F a later overlap.
        return [(d,1.0) for d in (range(9,21) if text!=SECRET else range(0,10))]


def fake(i,slot,body):
    data=json.loads(body)
    context=json.loads(data["messages"][1]["content"])
    require_no_keys={"labels","qid","positive_ids","doc_ids"}
    if set(context)&require_no_keys:
        raise AssertionError("gold leak")
    if slot.startswith("P_plan"):
        result=dict(issues=["issue"],queries=["alpha","beta"])
    elif slot.startswith("P_check"):
        result=dict(rows=[["missing","",SECRET+" tag"]])
    elif slot.startswith("P_verify"):
        result=dict(rows=[["direct","D011:S001",""]])
    elif slot.startswith("R_rank"):
        if len(context["documents"])!=10 or context["evidence"]!=[["missing","",""]]:
            raise AssertionError("P expansion leaked into R")
        result=dict(refs=KEYS[::-1])
    elif slot.startswith("P_rank"):
        result=dict(refs=["D011"]+KEYS[:9])
    elif slot=="F_action1_1":
        if context!={"question":SECRET}:
            raise AssertionError("initial state leak")
        result=dict(tool="original",depth=10)
    elif slot=="F_action2_1":
        result=dict(tool="related",depth=20,source="D001:S001",query=SECRET+" tag")
    elif slot=="F_action3_1":
        result=dict(tool="audit",issues=["a"])
    elif slot=="F_audit1_1":
        result=dict(rows=[["weak","D011:S001",""]])
    elif slot=="F_action4_1":
        result=dict(tool="finish")
    elif slot=="F_free_rank_1":
        result=dict(refs=KEYS[:-1]+["D999"])
    elif slot=="F_free_rank_2":
        result=dict(refs=["D011" if i!=1 else "D998"])
    else:
        raise AssertionError("unexpected mock step "+slot)
    return dict(model="deepseek-flash",status="ok",raw=json.dumps(result),attempts=1,
                payload=hashlib.sha256(body).hexdigest(),reasoning_signal=True,
                reasoning_content=SECRET,api_key=SECRET,account=SECRET)


def run_mock(folder,af,i,transport=fake):
    def terms(s):
        return frozenset(s.split())
    with patch.object(af.base,"terms",terms),patch.object(af.e,"terms",terms),patch.object(af,"terms",terms):
        return record.collect(folder,af,DummyDB(),i,SECRET,SEED,transport)


def sample(root,af):
    rows=[run_mock(root,af,i) for i in range(3)]
    labels=[dict(qid=0,group=0,positive_ids=[0,10,49]),
            dict(qid=1,group=1,positive_ids=[9]),
            dict(qid=2,group=1,positive_ids=[10])]
    return rows,labels


def example(folder,rows,labels):
    return export.build(folder,rows,labels,["2026-12-14"]*2,"0"*64,fixture=True)


class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.af=vault.algorithms()
        cls.work=tempfile.TemporaryDirectory()
        cls.rows,cls.labels=sample(Path(cls.work.name),cls.af)

    @classmethod
    def tearDownClass(cls):
        cls.work.cleanup()

    def test_boundaries(self):
        z=self.rows[0]
        self.assertEqual(z["P"]["trace"]["events"][1]["ids"],list(range(9,21)))
        self.assertEqual(z["R"]["ranking"],list(range(9,-1,-1)))
        self.assertEqual(z["F"]["trace"]["events"][1]["link"],[0,1])
        self.assertEqual(z["F"]["trace"]["calls"][-1][1],2)
        self.assertEqual(z["F"]["ranking"][-1],10)
        self.assertEqual(self.rows[1]["F"]["status"],"invalid")
        self.assertEqual(self.rows[1]["F"]["ranking"],[])
        self.assertNotIn(SECRET,json.dumps(z))

    def test_no_resubmission(self):
        root=Path(self.work.name)
        def forbidden(*a):
            raise AssertionError("duplicate request")
        self.assertEqual(run_mock(root,self.af,0,forbidden),self.rows[0])
        self.assertEqual(run_mock(root,self.af,0,None),self.rows[0])
        for file in (root/"calls/0").glob("*.json"):
            self.assertFalse(set(load(file))&{"reasoning_content","api_key","account"})

    def test_block_unknown_receipt(self):
        def interrupted(*args):
            raise TimeoutError()
        with tempfile.TemporaryDirectory() as root:
            d=Path(root)
            with self.assertRaises(TimeoutError):
                run_mock(d,self.af,0,interrupted)
            for send in [fake,None]:
                with self.assertRaises(record.Pending):
                    run_mock(d,self.af,0,send)
            self.assertFalse((d/"records/0.json").exists())

    def test_receipt_loss_is_not_a_new_request(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            run_mock(root,self.af,0)
            for ext in ("json","sent"):
                (root/"calls/0"/("P_plan_1."+ext)).unlink()
            with self.assertRaises(record.Pending):
                run_mock(root,self.af,0,lambda *a:self.fail("duplicate debit"))

    def test_bootstrap_against_pinned_implementation(self):
        import boot_groups
        from metrics import bootstrap
        x=["aaaa","aaaa","bbbb","different"]
        differences=[1.0,0.5,-0.5,0.25]
        groups=dict(enumerate(boot_groups.clusters(x)))
        self.assertEqual(len(groups),3)
        expected=boot_groups.paired(x,differences)
        actual=next(bootstrap(groups,[differences],boot_groups.REPS))
        self.assertEqual(actual,(expected["lower"],expected["upper"]))

    def test_tampering(self):
        def append(q): q["F"]["trace"].update(query=SECRET)
        def rank(q): q["P"]["ranking"][0]=49
        def dupe(q): q["R"]["ranking"][1]=9
        def cheat(q): q["R"]["trace"]["events"]=[]
        def raw(q): q["F"]["trace"]["events"][0]["ids"][0]=False
        def unknown(q): q["P"]["status"]="timeout"
        def stop(q): q["F"]["trace"]["stop"]="limit"
        def evidence(q): q["P"]["trace"]["events"][2]["rows"][0][1]=49
        for mutate in [append,rank,dupe,cheat,raw,unknown,stop,evidence]:
            with self.subTest(case=mutate.__name__):
                row=copy.deepcopy(self.rows[0])
                mutate(row)
                with self.assertRaises(ValueError):
                    validate(row)

    def test_paper_statistics(self):
        result=score(self.rows,self.labels,True)
        self.assertEqual(len(result["per_query.csv"]),18)
        h={x["method"]:x for x in result["main.csv"] if x["scope"]=="all"}
        self.assertAlmostEqual(h["P"]["recall10"],(2/3+0+1)/3)
        self.assertAlmostEqual(h["F"]["recall10"],(2/3+0+1)/3)
        self.assertEqual(h["P"]["matches5"],3)
        self.assertEqual(h["E12P"]["recall10"],h["R"]["recall10"])
        self.assertEqual(result["paired.csv"][0]["groups"],2)
        p=next(x for x in result["origins.csv"] if x["method"]=="P" and x["qid"]==0)
        self.assertEqual([p["later_selected"],p["unseen"]],[1,1])
        with self.assertRaises(ValueError):
            score(self.rows,self.labels)
        with self.assertRaises(ValueError):
            score(self.rows[::-1],self.labels,True)

    def test_separation(self):
        with tempfile.TemporaryDirectory() as root:
            d=Path(root)
            with patch("reference.rebuild",side_effect=AssertionError("label leak")):
                with self.assertRaises(FileNotFoundError):
                    export.release(d/"absent",d/"release")
            self.assertFalse((d/"release").exists())
            with self.assertRaises(FileNotFoundError):
                export.inventory(d)
            path=d/"x"
            vault.commit(path,["one"])
            with self.assertRaises(ValueError):
                vault.commit(path,["replacement"])
            self.assertEqual(load(path),["one"])

    def test_seal_detects_later_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            sample(root,self.af)
            vault.commit(root/"config.json",{"created":"2026-12-14T01:00:00+00:00","program":vault.program()})
            af=self.af
            class OfflineStudy:
                def __init__(self,path):
                    self.path=path
                def collect(self,i):
                    return run_mock(self.path,af,i,None)
            with patch.object(export,"Study",OfflineStudy),patch.object(export,"N",3):
                export.seal(root)
                self.assertEqual(export.verify_seal(root)[0],"2026-12-14")
                with self.assertRaises(ValueError):
                    export.seal(root)
                with (root/"calls/0/P_plan_1.sent").open("ab") as fp:
                    fp.write(b"changed")
                with self.assertRaises(ValueError):
                    export.verify_seal(root)

    def test_portable_bundle(self):
        with tempfile.TemporaryDirectory() as root:
            d=Path(root)
            candidate=d/"fixture"
            candidate.mkdir()
            example(candidate,self.rows,self.labels)
            for file in candidate.rglob("*"):
                if file.is_file():
                    self.assertNotIn(SECRET.encode(),file.read_bytes())
            with self.assertRaises(ValueError):
                replay.reproduce(candidate)
            cmd=[sys.executable,"-B","-S",str(candidate/"replay.py"),"--allow-fixture","--out",str(d/"tables")]
            x=subprocess.run(cmd,cwd=d,capture_output=True,text=True,env={"PATH":os.defpath})
            self.assertEqual(x.returncode,0,x.stderr)
            self.assertIn("18 rankings",x.stdout)
            for table in replay.TABLES:
                self.assertEqual(sha(candidate/"tables"/table),sha(d/"tables"/table))
            (candidate/"private.log").write_text(SECRET)
            cmd=cmd[:-2]+["--check-stage"]
            x=subprocess.run(cmd,cwd=d,capture_output=True,text=True,env={"PATH":os.defpath})
            self.assertNotEqual(x.returncode,0)
            self.assertIn("staging area",x.stderr)
            with (candidate/"predictions.jsonl").open("ab") as fp:
                fp.write(b"{}\n")
            with self.assertRaises(ValueError):
                replay.reproduce(candidate,allow_fixture=True)


if __name__=="__main__":
    unittest.main()
