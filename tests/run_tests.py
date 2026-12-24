#!/usr/bin/env python3
"""Run original checks, audit regression cases, then integration tests. Offline."""
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def main():
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1",
               PYTHONPATH=os.pathsep.join([str(HERE), str(HERE / "archive")]))
    for args in (["tests/test_legacy.py"],["tests/test_audit.py",str(ROOT)],
                 ["-m","unittest","discover","-s","tests","-p","test_*.py","-v"],
                 ["-m","unittest","discover","-s","tests/archive","-p","test_*.py","-v"]):
        if subprocess.call([sys.executable, "-B"] + args, cwd=ROOT, env=env):
            return 1
    for script in ("tests/check_tiktok_v330.py","tests/check_v333.py"):
        if subprocess.call([sys.executable,"-B",script,str(ROOT)],cwd=ROOT,env=env):
            return 1
    print("All required checks passed. See unittest output for optional skips.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
