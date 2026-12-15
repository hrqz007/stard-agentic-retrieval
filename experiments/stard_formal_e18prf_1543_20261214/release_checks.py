"""Extend the original reviewed archive by allowlist, keeping the sealed inputs intact."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

source = Path("STARD-E18-1543-reproduction.zip")
out = Path("STARD-E18-1543-offline.zip")
assert __debug__ and not out.exists()
assert sha256(source.read_bytes()).hexdigest() == "c71ab8f5efa9457aa0a907869b017b76274491128cdad6189c06df67a545c5d0"
with ZipFile(source) as arc:
    assert arc.testzip() is None
    data = {n:arc.read(n) for n in arc.namelist() if n!="CHECKSUMS.sha256"}
assert len(data)==28
for name in ("verify.py","compare.py","robust.py","signals.json","robustness.json","ranking_check.json"):
    data[name] = Path(name).read_text(encoding="utf-8").rstrip().encode("utf-8")+b"\n"
data["README.md"] = ("""# STARD E18 | Offline verification

解压后在本目录执行 `python -B -S verify.py`，建议使用 CPython 3.12。只用标准库，不联网，不调用模型，不修改原表。全部通过时最后一行显示 5 tables and 5 supplemental outputs。主结果在 replay/tables/main.csv，配对差值在 paired.csv。F、P、R 分别表示自主检索、基于初始结果的诊断补检和仅重排。

附加文件 ranking_check.json 核对各截断位的宏召回及二值相关性 nDCG@10，robustness.json 做技术异常敏感性分析。后者每对数字依次为宏 Recall@5、Recall@10。signals.json 仅标记接口未返回可观测思考信号的题号，不能据此断定模型没有思考。模型调用和统计复算是两件事：本包可以复算已封存结果，不承诺重新调用模型输出相同内容。

Run `python -B -S verify.py` from the extracted root to check all hashes and replay the tables plus descriptive analyses. The two entries per method in robustness.json are macro recall at 5 and 10. signals.json lists question IDs without an observable reasoning signal in at least one response, not proof that reasoning was disabled. ranking_check.json includes binary nDCG at 10 normalized over the smaller of 10 and the number of annotated positives. No external calls. See replay/README.md for scope and attribution.

""".encode("utf-8") + data["README.md"])
for n,b in data.items():
    assert not re.search(rb"(?i)(sk-[a-z0-9]{24,}|authorization.{0,3}bearer|/home/ubuntu/|[\w.-]+@[\w.-]+\.[a-z]{2,}|-----BEGIN [A-Z ]*PRIVATE KEY)",b),n
data["CHECKSUMS.sha256"]="".join(sha256(b).hexdigest()+"  "+n+"\n" for n,b in sorted(data.items())).encode()
with TemporaryDirectory(dir=".") as td:
    dest = Path(td)
    candidate = dest/"release.zip"
    with ZipFile(candidate,"x") as arc:
        for name,b in sorted(data.items()):
            entry = ZipInfo(name,(2026,12,14,13,0,0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            arc.writestr(entry,b,compress_type=ZIP_DEFLATED,compresslevel=9)
    with ZipFile(candidate) as arc:
        assert len(arc.namelist()) == len(data) and arc.testzip() is None
        assert all(arc.read(n)==b for n,b in data.items())
        arc.extractall(dest/"check")
    subprocess.run([sys.executable,"-B","-S","verify.py"],cwd=dest/"check",check=True)
    candidate.rename(out)
print("files",len(data),"checksum list",sha256(data["CHECKSUMS.sha256"]).hexdigest())
print("release",out.stat().st_size,sha256(out.read_bytes()).hexdigest())
