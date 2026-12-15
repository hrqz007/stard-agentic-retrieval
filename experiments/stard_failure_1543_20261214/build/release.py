from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile,ZIP_DEFLATED
import shutil,json

here=Path(__file__).resolve().parent
src=here.parent
out=src/"outputs"/"STARD-1543-V1"
def hashf(p):
    return sha256(p.read_bytes()).hexdigest()

manifest=src/"BASELINE.sha256"
assert hashf(manifest)=="e4c88d61b65d2c539af966be9f43265805bcc31765247bf3ff85dd6fd931d6fe"
n=0
for line in manifest.read_text().splitlines():
    digest,file=line.split("  ")
    if file in ("prefix.jsonl","tail.jsonl.gz","cases.jsonl","targets.jsonl"):continue
    p=(here if file=="tables.json.gz" else src)/file
    assert hashf(p)==digest,(p,hashf(p),digest)
    n+=1
assert n==15
book=out/"第一阶段-1543题扩检与补检清单.xlsx"
assert hashf(book)=="73dab98d27306b67db8e5f14e70c4b18e4296e06cf2601c998df3ea15865b511"
for s,t in [("protocol_v1.md","总体实验方案-V1.0.md"),("report.md","第一阶段-检索失败分布报告.md")]:
    f=out/t
    if not f.exists(): shutil.copyfile(src/s,f)
    assert hashf(f)==hashf(src/s)
items={f.name:f for f in [out/"总体实验方案-V1.0.md",out/"第一阶段-检索失败分布报告.md",book]}
for name in ("BASELINE.md","BASELINE.sha256","lock_v1.json","summary.json","prefix_receipt.json","replay_receipt.json","score_lock.json","score_receipt.json","verified.json"):
    items["基线记录/"+name]=src/name
file=out/"STARD-1543题-实验方案与第一阶段结果.zip"
with ZipFile(file,"x",compression=ZIP_DEFLATED,compresslevel=9) as z:
    for name,f in items.items(): z.write(f,name)
with ZipFile(file) as z:
    assert not z.testzip() and len(z.namelist())==len(items) and all(z.read(key)==f.read_bytes() for key,f in items.items())
print("Server matches",n,"archive entries",len(items),"bytes",file.stat().st_size,"SHA",hashf(file))
