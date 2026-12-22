#!/usr/bin/env python3
"""Copy runtime files into a local skills folder. Keep complete update backups."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

NAME = "competitor-ad-teardown"
SRC = Path(__file__).resolve().parents[1]
TARGETS = {"agents": "~/.agents/skills", "claude": "~/.claude/skills",
           "codex": "~/.agents/skills", "opencode": "~/.config/opencode/skills"}
from resources import FILES
MANIFEST = ".teardown-files.json"


def identity(root):
    text = (root/"SKILL.md").read_text(encoding="utf-8-sig")
    return bool(re.search(r"(?m)^name:\s*competitor-ad-teardown\s*$",text[:600]))


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install(src, parent, force=False, dry=False):
    src, parent = src.resolve(), parent.expanduser().resolve()
    dest = parent/NAME
    if dest.is_symlink() or src == dest.resolve() or src in dest.resolve().parents or dest.resolve() in src.parents:
        raise ValueError("Source and destination must be separate and non-nested")
    if not identity(src) or any(not (src/k).is_file() or (src/k).is_symlink() for k in FILES):
        raise ValueError("Source is incomplete. Use the unpacked release.")
    if dest.exists():
        if not force:
            raise ValueError("Already installed. Use --force only to update this skill.")
        if not dest.is_dir() or not identity(dest):
            raise ValueError("Unrecognized destination. Refusing to replace.")
        if any(f.is_symlink() for f in dest.rglob("*")):
            raise ValueError("Move local symlinks outside the skill before updating.")
    print(("Would install to " if dry else "Target "),dest)
    if dry:
        return
    parent.mkdir(parents=True, exist_ok=True)
    backup = None
    with tempfile.TemporaryDirectory(dir=parent, prefix=".teardown-stage-") as td:
        staged = Path(td)/NAME
        hashes = {}
        for k in FILES:
            target = staged/k
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(src/k, target)
            hashes[k] = checksum(src/k)
            if checksum(target) != hashes[k]:
                raise ValueError("Staging check failed")
        (staged/MANIFEST).write_text(json.dumps(hashes,indent=2),encoding="utf-8")
        if dest.exists():
            if (dest/MANIFEST).exists():
                old = json.loads((dest/MANIFEST).read_text(encoding="utf-8"))
                for name in FILES:
                    f = dest/name
                    if f.is_file() and checksum(f) not in (hashes[name],old.get(name)):
                        raise ValueError("Locally edited runtime file. Merge first: " + name)
            for existing in dest.rglob("*"):
                name = existing.relative_to(dest).as_posix()
                if (not existing.is_file() or name in FILES or name == MANIFEST or
                        "__pycache__" in existing.parts or ".git" in existing.parts or name.endswith(".pyc")):
                    continue
                target = staged/name
                target.parent.mkdir(exist_ok=True,parents=True)
                shutil.copy2(existing,target)
            # Keep backups outside the automatically discovered skills directory.
            store = parent.parent/".competitor-ad-teardown-backups"
            store.mkdir(exist_ok=True,mode=0o700)
            backup = store/uuid.uuid4().hex
            os.replace(dest,backup)
        try:
            os.replace(staged,dest)
        except BaseException:
            if backup is not None and not dest.exists():
                os.replace(backup,dest)
            raise
    if backup:
        print("Previous version preserved at",backup)
    print("Installed. Ask your AI to use competitor-ad-teardown.")
    return backup


def main():
    p = argparse.ArgumentParser(description=__doc__)
    choose = p.add_mutually_exclusive_group()
    choose.add_argument("--agent", choices=sorted(TARGETS))
    choose.add_argument("--target", type=Path)
    p.add_argument("--check",action="store_true",help="run doctor and an offline demo from the installation")
    p.add_argument("--list",action="store_true")
    p.add_argument("--force",action="store_true")
    p.add_argument("--dry-run",action="store_true")
    args = p.parse_args()
    if args.list or not (args.agent or args.target):
        for key, value in TARGETS.items():
            print(key,Path(value).expanduser())
        return 0
    try:
        parent=args.target or Path(TARGETS[args.agent])
        install(SRC,parent,args.force,args.dry_run)
        if args.check and not args.dry_run:
            dest=parent.expanduser().resolve()/NAME
            with tempfile.TemporaryDirectory() as tmp:
                demo=Path(tmp)/"demo"
                for cmd in (["doctor"],["demo","--out",str(demo)]):
                    subprocess.run([sys.executable,"-B",str(dest/"scripts/teardown.py"),*cmd],
                                   cwd=dest,check=True)
                if not json.loads((demo/"copy-bank.json").read_text(encoding="utf8")):
                    raise ValueError("Installed demo returned no reference")
            print("Installation verified. Offline diagnostics and demo passed.")
        return 0
    except subprocess.CalledProcessError:
        print("Files installed but verification failed. Review diagnostic output.",file=sys.stderr)
        return 2
    except (ValueError,OSError,AttributeError) as e:
        print("Installation stopped:",e,file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
