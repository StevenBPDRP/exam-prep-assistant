#!/usr/bin/env python3
"""Build a complete demo app from the repository examples."""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = Path(__file__).resolve().parent


def run(*args: str) -> None:
    cmd = [sys.executable, *args]
    print("\n$", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd=str(ROOT))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the bundled demo application")
    ap.add_argument("--dest", default=".demo/exam-prep", help="Output directory")
    ap.add_argument("--force", action="store_true", help="Reuse an existing non-empty output directory")
    args = ap.parse_args(argv)

    dest = (ROOT / args.dest).expanduser().resolve()
    if dest.exists() and any(dest.iterdir()) and not args.force:
        raise SystemExit(f"目录非空：{dest}\n如需重建请加 --force")

    scaffold = [str(ROOT / "scripts" / "scaffold.py"), "--dest", str(dest),
                "--name", "Exam Prep Demo", "--mark", "book", "--no-launcher", "--no-desktop"]
    if args.force:
        scaffold.append("--force")
    run(*scaffold)

    run(str(ROOT / "scripts" / "build_bank.py"), str(EXAMPLES / "questions.json"),
        "--project", str(dest), "--title", "Demo Question Bank", "--stats")

    note_target = dest / "content" / "demo-notes"
    shutil.copytree(EXAMPLES / "notes", note_target, dirs_exist_ok=True)
    run(str(ROOT / "scripts" / "build_notes.py"), "--content", str(dest / "content"), "--stats")

    run(str(ROOT / "scripts" / "ingest.py"), str(EXAMPLES / "materials"),
        "--out", str(dest / "extracted"))

    run(str(ROOT / "scripts" / "doctor.py"), str(dest))

    print("\nDemo ready:", dest)
    print("Open it with: python3", dest / "start.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
