"""保存标准测试、旧版存档兼容和可选另一Python解释器的真实输出。"""
import argparse
from pathlib import Path
import json
import os
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ENV = dict(os.environ,PYTHONIOENCODING="utf-8",PYTHONDONTWRITEBYTECODE="1")


def tests(python,name):
    p = subprocess.run([str(python),"-B","-m","unittest","discover","-s","tests","-v"],cwd=ROOT,env=ENV,capture_output=True,encoding="utf-8")
    text = p.stdout+p.stderr
    (ROOT/"results"/name).write_text(text,encoding="utf-8")
    assert p.returncode == 0,text[-4000:]
    count = int(re.search(r"Ran (\d+) tests",text).group(1))
    print(f"{name}: {count} tests passed",flush=True)
    return count


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compat-python",type=Path)
    args = parser.parse_args()
    (ROOT/"results").mkdir(exist_ok=True)
    summary = {"status":"passed","unit_tests":tests(Path(sys.executable),"unit_tests.txt")}
    if args.compat_python:
        summary["compatibility_unit_tests"] = tests(args.compat_python,"compatibility_python39.txt")
    sys.path.insert(0,str(ROOT))
    from chess_platform.recordings import RecordingStore
    from chess_platform.rules import GameFactory
    old = ROOT/"samples/legacy_stage1.json"
    if old.exists():
        loaded = RecordingStore().load(old,GameFactory())
        summary["legacy_v1_load"] = {"status":"passed","kind":loaded.config.kind,"events":len(loaded.events)}
    (ROOT/"results/validation.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
