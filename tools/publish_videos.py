#!/usr/bin/env python3
"""Publish a day's finished files to the `videos` branch, for the PC download script.

    python tools/publish_videos.py 2026-11-30

Branch layout:  <date>/english|arabic|hebrew/{1_macro.mp4, 1_macro_cover.png, ...}
The branch holds only the last KEEP_DAYS days and is rewritten as a single commit each time
(orphan + force-push of this one dedicated branch), so the repo does not grow by ~70 MB a day.
Never touches `main`.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from datetime import date as _date, timedelta
from pathlib import Path

REPO_URL = "https://github.com/amirfagh/markets-recap.git"
BRANCH = "videos"
KEEP_DAYS = 7
ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT.parent / "markets-recap-videos"  # separate checkout, outside the main repo
LANG_DIRS = {"en": "english", "ar": "arabic", "he": "hebrew"}


def git(*args: str, cwd: Path = WORK, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, check=check, capture_output=True, text=True)


def checkout() -> None:
    if (WORK / ".git").exists():
        git("fetch", "--depth", "1", "origin", BRANCH, check=False)
        if git("rev-parse", "--verify", f"origin/{BRANCH}", check=False).returncode == 0:
            git("checkout", "-B", BRANCH, f"origin/{BRANCH}")
        return
    WORK.mkdir(parents=True, exist_ok=True)
    git("init", "-q", "-b", BRANCH)
    git("remote", "add", "origin", REPO_URL)
    if git("fetch", "--depth", "1", "origin", BRANCH, check=False).returncode == 0:
        git("checkout", "-B", BRANCH, f"origin/{BRANCH}")
    for k, v in (("user.name", "amirfagh"), ("user.email", "amirfagh@users.noreply.github.com")):
        git("config", k, v)


def main() -> None:
    day = sys.argv[1]
    src = ROOT / "out" / day
    if not all((src / lang).is_dir() for lang in LANG_DIRS):
        sys.exit(f"missing out/{day}/{{en,ar,he}}")
    checkout()

    # Add (or replace) today's folder.
    dst_day = WORK / day
    if dst_day.exists():
        shutil.rmtree(dst_day)
    for lang, folder in LANG_DIRS.items():
        shutil.copytree(src / lang, dst_day / folder)

    # Keep only the last KEEP_DAYS dated folders.
    cutoff = (_date.fromisoformat(day) - timedelta(days=KEEP_DAYS - 1)).isoformat()
    for d in WORK.iterdir():
        if d.is_dir() and len(d.name) == 10 and d.name[4] == "-" and d.name < cutoff:
            shutil.rmtree(d)
    (WORK / "README.md").write_text(
        "# Daily videos\n\nGenerated files for the last 7 days, downloaded to the PC by "
        "`tools/windows/download-videos.ps1` (see main branch). This branch is rewritten daily.\n")

    days = sorted(p.name for p in WORK.iterdir() if p.is_dir() and not p.name.startswith("."))
    # One orphan commit with the current window, force-pushed to this dedicated branch only.
    git("checkout", "-q", "--orphan", "publish-tmp")
    git("add", "-A")
    git("commit", "-q", "-m", f"videos: {days[0]} .. {days[-1]}")
    for attempt in range(4):
        r = git("push", "-f", "origin", f"publish-tmp:{BRANCH}", check=False)
        if r.returncode == 0:
            break
        if attempt == 3:
            sys.exit(f"push failed: {r.stderr.strip()[-400:]}")
    git("checkout", "-q", "-B", BRANCH, "publish-tmp")
    git("branch", "-q", "-D", "publish-tmp", check=False)
    print(f"[videos] branch '{BRANCH}' now holds: {', '.join(days)}")


if __name__ == "__main__":
    main()
