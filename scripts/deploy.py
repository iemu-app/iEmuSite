#!/usr/bin/env python3
"""Publish dist/ into a checkout of the published tree (iemu-app.github.io).

Builds the sites, replaces the checkout's contents with dist/ and commits the
result under a message that names this repository's commit. The checkout's own
files that are not part of a build (.git, CNAME, .nojekyll, README.md) stay.

    deploy.py                    build, sync and commit in ../iemu-app.github.io
    deploy.py --push             also push the commit
    deploy.py --target DIR       use another checkout

Refuses to run from a tree with uncommitted changes, so that every published
commit names a source commit that produced it; --allow-dirty overrides that
for a trial run and marks the commit message.
"""

import argparse
import filecmp
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
KEEP = {".git", "CNAME", ".nojekyll", "README.md"}


def git(*args, cwd, capture=False):
    result = subprocess.run(["git", *args], cwd=cwd, check=True, text=True,
                            capture_output=capture)
    return result.stdout.strip() if capture else None


def sync(source, target):
    """Make target's contents equal source's, leaving the names in KEEP at its top."""
    for entry in target.iterdir():
        if entry.name in KEEP:
            continue
        if not (source / entry.name).exists():
            shutil.rmtree(entry) if entry.is_dir() else entry.unlink()
    for path in source.rglob("*"):
        destination = target / path.relative_to(source)
        if path.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
        elif not destination.is_file() or not filecmp.cmp(path, destination, shallow=False):
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
    for path in sorted(target.rglob("*"), reverse=True):
        relative = path.relative_to(target)
        if relative.parts[0] in KEEP or (source / relative).exists():
            continue
        shutil.rmtree(path) if path.is_dir() else path.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", type=Path, default=ROOT.parent / "iemu-app.github.io",
                        help="checkout of the published tree")
    parser.add_argument("--push", action="store_true", help="push the commit")
    parser.add_argument("--allow-dirty", action="store_true",
                        help="publish from a tree with uncommitted changes")
    args = parser.parse_args()

    target = args.target.resolve()
    if not (target / ".git").exists():
        sys.exit(f"deploy.py: {target} is not a Git checkout")
    dirty = bool(git("status", "--porcelain", cwd=ROOT, capture=True))
    if dirty and not args.allow_dirty:
        sys.exit("deploy.py: commit the source first, or pass --allow-dirty for a trial run")
    try:
        source = git("rev-parse", "--short", "HEAD", cwd=ROOT, capture=True)
    except subprocess.CalledProcessError:
        source = "uncommitted"

    subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / "build.py")], check=True)
    sync(DIST, target)
    (target / ".nojekyll").touch()

    git("add", "--all", cwd=target)
    if not git("status", "--porcelain", cwd=target, capture=True):
        print("deploy.py: the published tree already matches this build")
        return
    message = f"Publish iEmuSite {source}" + (" (uncommitted changes)" if dirty else "")
    git("commit", "--quiet", "-m", message, cwd=target)
    print(f"deploy.py: committed '{message}' in {target}")
    if args.push:
        git("push", cwd=target)
    else:
        print("deploy.py: not pushed; run again with --push, or push from the checkout")


if __name__ == "__main__":
    main()
