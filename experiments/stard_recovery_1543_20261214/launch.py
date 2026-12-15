"""Launcher correction: pin the V1.1 dispatcher before legacy depth.py adds to sys.path.
The initial launch aborted in generate() before issuing its first request.
"""
from pathlib import Path
import hashlib, sys
P=Path(__file__).resolve().parent
A=P.parent/"stard_visible_1543_20261214"
assert hashlib.sha256((A/"collect.py").read_bytes()).hexdigest()=="ac43131b0642e09477e902983947aa10999cd332a39e24fcac78fa5ce07f9c58"
assert hashlib.sha256((P/"lock.json").read_bytes()).hexdigest()=="dbed959c3187997c1464698481d0d88b2eaa3ec71b2b4b2b3c4404e0127de730"
sys.path.insert(0,str(A))
import collect
sys.path.insert(0,str(P))
import batch as job
assert Path(collect.__file__)==A/"collect.py" and job.api is collect
assert job.outfile("Q",0)==P/"calls/Q_0.json"
assert job.prior_decode.__file__==str(A/"predict.py")
job.locked()
def check():
    assert job.read("launch_lock.json")["launcher"]==job.filehash(Path(__file__))

if __name__=="__main__":
    if sys.argv[1]=="pin":
        assert not list((P/"calls").iterdir())
        job.prior_decode.test()
        db=job.old.corpus()
        v=job.dataset()[0]
        for tag in ("route","W","H"):
            print(tag,[(s,i,len(b),u) for s,i,b,u in job.generate(tag,[v],db,1)])
        job.save("launch_lock.json",dict(time=job.now(),prior=job.filehash(P/"lock.json"),calls_before=0,
             launcher=job.filehash(Path(__file__)),dispatcher=job.filehash(Path(collect.__file__))))
    else:
        check()
        assert sys.argv[1] in ("route","search","pilot","T","D","H")
        job.run(sys.argv[1],int(sys.argv[2]),int(sys.argv[3]))
