#!/usr/bin/env python3
"""Test, package an explicit allowlist, verify archive, then smoke-install it offline."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from install import FILES, NAME
from teardown import VERSION

ROOT = Path(__file__).resolve().parents[1]
EXTRA = ["tests/test_v3140.py","examples/browser-import-example.json","examples/relay-report-example.md","tests/archive/test_v3130.py","tests/archive/test_v3120.py","tests/test_search_coverage.py","tests/archive/test_v3110.py","tests/archive/test_v3100.py","tests/archive/test_v390.py","tests/archive/test_v380.py","tests/test_egress.py","tests/test_market.py","tests/archive/test_v360.py","tests/live_lookup.py","tests/archive/test_v350.py","tests/archive/test_v343.py","tests/live_linkedin.py","tests/live_media.py","examples/coffee-live-report.md","tests/archive/test_v342.py","tests/archive/test_v341.py","tests/live_smoke.py","tests/archive/test_v340.py",
    ".github/workflows/tests.yml", ".gitattributes", ".gitignore", "README.md", "README.en.md",
    "CHANGELOG.md", "CONTRIBUTING.md", "TESTING.md", "tests/archive/test_v31.py", "tests/archive/test_v312.py", "tests/archive/test_v331.py", "tests/check_tiktok_v330.py",
    "tests/check_v333.py", "tests/archive/test_v334.py",
    "examples/copy-bank.html", "examples/example-report.md", "scripts/install.py",
    "scripts/build_release.py", "tests/test_audit.py", "tests/test_legacy.py",
    "tests/test_release.py", "tests/run_tests.py", "tests/market_rows.json", "tests/sample_ads.json"
]


def run(*args, cwd):
    subprocess.run([sys.executable,"-B",*map(str,args)],cwd=cwd,check=True)


def build(out,runtime=False):
    if out.exists() or out.suffix.lower() != ".zip":
        raise ValueError("Choose a fresh .zip path")
    out.parent.mkdir(parents=True,exist_ok=True)
    run("tests/run_tests.py",cwd=ROOT)
    with tempfile.TemporaryDirectory(dir=out.parent) as d:
        tmp=Path(d)
        archive=tmp/"checked.zip"
        run("scripts/teardown.py","demo","--out",tmp/"demo",cwd=ROOT)
        if (ROOT/"examples/copy-bank.html").read_text(encoding="utf-8") != (tmp/"demo/copy-bank.html").read_text(encoding="utf-8"):
            raise ValueError("Refresh examples/copy-bank.html from the current demo first")
        # Both archives install identical runtime files. Keep developer-only content out of the user ZIP.
        names=sorted(FILES+(["scripts/install.py","START.md"] if runtime else EXTRA+["START.md"]))
        if len(set(names))!=len(names):
            raise ValueError("Duplicate release path")
        with zipfile.ZipFile(archive,"w") as z:
            for name in names:
                path=ROOT/name
                if path.is_symlink() or ROOT not in path.resolve().parents:
                    raise ValueError("Only regular source files can be packaged")
                info=zipfile.ZipInfo(NAME+"/"+name,(2026,12,22,0,0,0))
                info.create_system=3
                info.external_attr=0o100644 << 16
                z.writestr(info,path.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
        with zipfile.ZipFile(archive) as z:
            if z.testzip() is not None or sorted(z.namelist())!=[NAME+"/"+n for n in names]:
                raise ValueError("ZIP integrity check failed")
            z.extractall(tmp/"unpacked")
        release=tmp/"unpacked"/NAME
        run("scripts/install.py","--target",tmp/"skills",cwd=release)
        run("scripts/teardown.py","doctor",cwd=tmp/"skills"/NAME)
        run("scripts/teardown.py","demo","--out",tmp/"result",cwd=tmp/"skills"/NAME)
        for name in ("NOTICE.md","LICENSE","skill.yaml","SKILL.md"):
            if (tmp/"skills"/NAME/name).read_bytes() != (release/name).read_bytes():
                raise ValueError("Installed resource mismatch: " + name)
        records=json.loads((tmp/"result/copy-bank.json").read_text(encoding="utf-8"))
        if not records or not all(r["source_status"]=="可回查" for r in records):
            raise ValueError("Demo verification failed")
        if runtime and archive.stat().st_size>135*1024:
            print("Installer exceeds 135 KiB. Review runtime resources.",file=sys.stderr)
        archive.rename(out)
    print("Release",VERSION, len(names),"files",len(records),"references")
    print(out)
    print("SHA256",hashlib.sha256(out.read_bytes()).hexdigest())


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--runtime",action="store_true",help="build streamlined install ZIP with all runtime capabilities")
    args=p.parse_args()
    build(args.out.resolve(),args.runtime)
