#!/usr/bin/env python3
"""把整理好的 Markdown 笔记索引成 content/index.json（前端左侧目录 + 章内提纲）。

约定：
  content/
    <笔记集>/            ← 一个子目录 = 一组笔记（显示为左侧一个分组标题）
      00-xxx.md
      01-xxx.md
      _meta.json        ← 可选：{"name": "显示名", "groups": {"00-xxx.md": "入门"}}
    单篇.md             ← 也支持直接放在 content 根下

用法：
  python3 build_notes.py --content <项目>/content [--stats]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from common import ensure_dir


def slugify(text: str) -> str:
    text = text.strip().lower()
    text = re.sub(r"[^\w\u4e00-\u9fff\- ]", "", text)
    return re.sub(r"\s+", "-", text)


def natural_key(path: Path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", path.name)]


def read_md(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig", errors="replace")


def parse_doc(path: Path, source_id: str, order: int, group: str, rel_file: str) -> dict:
    text = read_md(path)
    headings = []
    title = None
    for line in text.splitlines():
        m = re.match(r"^(#{1,4})\s+(.+?)\s*$", line)
        if not m:
            continue
        level, heading = len(m.group(1)), m.group(2).strip()
        if level == 1 and title is None:
            title = heading
        headings.append({"level": level, "text": heading, "anchor": slugify(heading)})
        if len(headings) >= 400:
            break
    if not title:
        title = re.sub(r"^\d+[-_.、\s]*", "", path.stem) or path.stem
    return {
        "id": f"{source_id}:{order:02d}",
        "source": source_id,
        "group": group,
        "order": order,
        "title": title,
        "file": rel_file,
        "headings": headings,
        "size": len(text),
    }


def build_source(folder: Path) -> dict:
    source_id = folder.name
    meta = {}
    meta_path = folder / "_meta.json"
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            meta = {}
    groups = {str(k): str(v) for k, v in (meta.get("groups") or {}).items()}
    default_group = meta.get("default_group") or "章节"
    files = sorted([p for p in folder.glob("*.md") if not p.name.startswith("_")], key=natural_key)
    docs = []
    for i, f in enumerate(files):
        docs.append(parse_doc(f, source_id, i, groups.get(f.name, default_group), f"{source_id}/{f.name}"))
    return {
        "id": source_id,
        "name": meta.get("name") or f"{source_id}",
        "repo_url": meta.get("repo_url", ""),
        "docs": docs,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成笔记索引")
    ap.add_argument("--content", required=True, help="content 目录")
    ap.add_argument("--name", default="本地笔记", help="单一笔记集时的显示名")
    ap.add_argument("--stats", action="store_true")
    args = ap.parse_args(argv)

    content = Path(args.content).expanduser().resolve()
    if not content.exists():
        raise SystemExit(f"目录不存在：{content}")
    ensure_dir(content)

    sources = []
    loose = sorted([p for p in content.glob("*.md") if not p.name.startswith("_")], key=natural_key)
    if loose:
        docs = [parse_doc(p, "notes", i, "章节", p.name) for i, p in enumerate(loose)]
        sources.append({"id": "notes", "name": args.name, "repo_url": "", "docs": docs})
    for sub in sorted([p for p in content.iterdir() if p.is_dir()], key=natural_key):
        if not list(sub.glob("*.md")):
            continue
        sources.append(build_source(sub))

    if not sources:
        raise SystemExit("content 目录下没有 .md 笔记")

    index = {
        "synced_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "sources": sources,
    }
    out = content / "index.json"
    out.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")

    total_docs = sum(len(s["docs"]) for s in sources)
    print(f"笔记索引已写入 {out}")
    print(f"{len(sources)} 个笔记集，共 {total_docs} 篇")
    if args.stats:
        for s in sources:
            print(f"\n[{s['name']}]")
            for d in s["docs"]:
                print(f"  {d['order']:02d} {d['title']}  （{d['size']} 字，{len(d['headings'])} 个标题）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
