"""Opt-in black-box test of the installed command. No preselected ad, sample or account."""
from pathlib import Path
import argparse
import json
import os
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
GUARD=r'''
from pathlib import Path
import os, sys, runpy
root=Path(sys.argv[1])
sys.path.insert(0,str(root/"scripts"))
def guard(event, args):
    if event in ("subprocess.Popen","os.system","os.exec","os.posix_spawn","webbrowser.open"):
        raise RuntimeError("Subprocess or browser blocked")
    if event=="import" and args[0].split(".")[0] in {
            "playwright","selenium","webbrowser","keyring","scavio","tiktok","pyppeteer"}:
        raise RuntimeError("Browser or account adapter blocked")
    if event=="http.client.send":
        sent=bytes(args[1]).lower()
        if any(s in sent for s in (b"authorization:",b"cookie:",b"x-api-key:",b"access_token=")):
            raise RuntimeError("Credential-bearing request blocked")
sys.addaudithook(guard)
sys.argv=[str(root/"scripts/teardown.py"),"lookup",*sys.argv[2:]]
runpy.run_path(sys.argv[0],run_name="__main__")
'''


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=ROOT)
    parser.add_argument("--term",required=True)
    parser.add_argument("--country",required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--links",type=Path,help="optional new host search results")
    parser.add_argument("--category",help="optional Facebook category")
    parser.add_argument("--proxy",action="store_true")
    parser.add_argument("--execute",action="store_true")
    args=parser.parse_args()
    if not args.execute:
        print("Preview only. Add --execute to fetch public sources for both platforms.")
        return 0
    out=args.out.resolve()
    if out.exists():
        parser.error("Use a fresh destination")
    with tempfile.TemporaryDirectory() as td:
        env=dict(HOME=td,USERPROFILE=td,PATH=td,PYTHONUTF8="1")
        # Preserve only CA trust paths. Never turn TLS verification off.
        for k in ("SSL_CERT_FILE","SSL_CERT_DIR"):
            if k in os.environ:
                env[k]=os.environ[k]
        if os.name=="nt":
            env["SYSTEMROOT"]=os.environ["SYSTEMROOT"]
        cmd=[sys.executable,"-I","-B","-X","utf8","-c",GUARD,str(args.root.resolve()),
             "--term",args.term,"--country",args.country,"--out",str(out)]
        if args.links:
            cmd+=["--links",str(args.links.resolve())]
        if args.category:
            cmd+=["--category",args.category]
        # Only the existing network settings used by lookup. No secret in argv or files.
        for name in ("HTTPS_PROXY","ALL_PROXY","NO_PROXY"):
            value=os.environ.get(name.lower(),os.environ.get(name,""))
            if value:
                env[name]=value
        if "HTTPS_PROXY" in env:
            env.pop("ALL_PROXY",None)
        if args.proxy:
            cmd.append("--proxy")
        proc=subprocess.run(cmd,cwd=td,env=env,timeout=480)
        info=out/"diagnostic.json"
        if info.is_file():
            print(info.read_text(encoding="utf8"))
        if proc.returncode:
            return proc.returncode
    def read(name):
        return json.loads((out/(name+".json")).read_text(encoding="utf8"))
    status=read("status")
    entries=read("matches")
    for platform in ("facebook","tiktok"):
        good=[r for r in entries if r["platform"]==platform and r.get("publisher")
              and r.get("body") and r.get("matched_term")==args.term
              and r.get("country")==args.country.upper() and r.get("detail_checked") is True
              and r.get("country_basis") in {"region","target","seen"}
              and r.get("source_url","").startswith("https://") and r.get("source_kind")!="list_only"]
        if not good:
            print(platform,"no attributable public ad. Inspect status.json")
            return 2
        for r in good:
            print(platform,r["publisher"][:85],r["source_url"],r["country_basis"])
    caps=status["capabilities"]
    if caps["http"]!="reachable" or caps["api_used"] or caps["browser_used"]:
        return 2
    print("Market and keyword evidence passed. Check product fit and the country evidence type.")
    return 0


if __name__=="__main__":
    sys.exit(main())
