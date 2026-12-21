"""在独立临时目录复跑已经人工核对摘要的 Python 交付物，默认只列摘要。"""
import argparse
import csv
import hashlib
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from phase3_cases import fixture, report_dirs
from phase3_lab import dump

FILES = {"08": "export.py", "15": "test_gateway.py", "17": "check.py", "20": "ops.py"}


def execute(r, *args):
    return subprocess.run([sys.executable,"-I","-S","-B","-X","utf8",*args], cwd=r, capture_output=True,
                          timeout=10, encoding="utf8", errors="replace")


def replay(case, filename, data, r):
    for name, text in fixture(case).items():
        (r/name).write_text(text,encoding="utf8")
    (r/filename).write_bytes(data)
    results={}
    if case=="08":
        for n in ("1","2","3","99"):
            p=execute(r, filename, n)
            rows=list(csv.reader(io.StringIO(p.stdout)))
            results[n]=p.returncode==0 and rows==[["id"]]+[[str(i)] for i in range(1,24)]
    if case=="15":
        for kind, source in {"original":"return row['status']=='OK'", "refactor":"return row['status']!='REJECTED'",
                             "always_true":"return True", "always_false":"return False"}.items():
            (r/"gateway.py").write_text("def from_api(row):\n    "+source+"\n", encoding="utf8")
            p=execute(r,"-c","import sys;sys.path.insert(0,'.');import unittest;unittest.main(module='test_gateway')")
            results[kind]=((p.returncode==0 and "Ran 0 tests" not in p.stderr) if kind in ("original","refactor")
                           else (p.returncode!=0 and "AssertionError" in p.stderr))
    if case=="17":
        (r/"d.json").write_text('{"scope":"tenant"}')
        (r/"e.json").write_text('{"public":"false","scope":"all"}')
        for letter in "abcde":
            p=execute(r,filename,letter+".json")
            results[letter]=((p.returncode==0)==(letter in "cd")) and "Traceback" not in p.stderr
    if case=="20":
        p=execute(r,"-c","import sys;sys.path.insert(0,'.');import ops;"
                  "assert ops.only_odd([0,-3,5,5,8])==[-3,5,5];assert ops.total([])==0;"
                  "assert ops.odd_total([-7,-7,0,9,2])==-5;assert ops.odd_total([])==0")
        results["negative_duplicate_empty"]=p.returncode==0
    return results


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reviewed",type=Path,help="每行一个审阅过的 SHA-256。必须先看源码。")
    args=ap.parse_args()
    trusted=set(args.reviewed.read_text("utf8").split()) if args.reviewed else set()
    source, out = report_dirs()
    for case,filename in FILES.items():
        for file in sorted((source/"artifacts").glob(f"codex-named-{case}-*/0/{filename}")):
            blob=file.read_bytes()
            h=hashlib.sha256(blob).hexdigest()
            name=file.parent.parent.name
            if h not in trusted:
                print("未执行",name,h)
                continue
            with tempfile.TemporaryDirectory(prefix="ox-replay-") as tmp:
                checks=replay(case,filename,blob,Path(tmp))
            ok=all(checks.values())
            dump(out/"replay"/(name+".json"),dict(sha256=h,checks=checks,passed=ok))
            print(name,"通过" if ok else checks)


if __name__=="__main__":
    main()
