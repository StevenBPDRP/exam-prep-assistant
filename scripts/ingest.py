#!/usr/bin/env python3
"""把 PDF / Word / Markdown / 文本 解析成干净的 Markdown，供后续拆题和整理笔记。

设计原则：
1. 只用标准库；PDF 需要 pymupdf 或系统 pdftotext，缺了会给出明确提示而不是崩掉。
2. 扫描版 PDF（无文本层）会被标记 needs_ocr=true，同时尽量把每页渲染成 PNG，
   便于后续用视觉模型识别或用「原题截图」核对。
3. 输出的 Markdown 保留页码标记 <!-- p:3 -->，方便回溯到原页。

用法：
  python3 ingest.py <文件或目录>... --out <项目目录>/extracted
  python3 ingest.py scan.pdf --out /tmp/x --render-pages
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from common import ensure_dir

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

TEXT_EXT = {".md", ".markdown", ".txt", ".text"}
DOCX_EXT = {".docx"}
PDF_EXT = {".pdf"}



def read_text_any(path: Path) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "big5"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


# ------------------------------------------------------------------ PDF
def pdf_text_pymupdf(path: Path):
    try:
        import pymupdf  # type: ignore
    except ImportError:
        try:
            import fitz as pymupdf  # type: ignore
        except ImportError:
            return None
    doc = pymupdf.open(path)
    try:
        return [(i + 1, page.get_text("text") or "") for i, page in enumerate(doc)]
    finally:
        doc.close()


def pdf_text_poppler(path: Path):
    exe = shutil.which("pdftotext")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "-layout", "-enc", "UTF-8", str(path), "-"],
            capture_output=True, check=False, timeout=300,
        )
    except Exception:
        return None
    if out.returncode != 0 or not out.stdout.strip():
        return None
    pages = out.stdout.decode("utf-8", errors="replace").split("\f")
    return [(i + 1, p) for i, p in enumerate(pages) if p is not None]


def render_pdf_pages(path: Path, outdir: Path, stem: str, zoom: float = 1.6) -> int:
    try:
        import pymupdf  # type: ignore
    except ImportError:
        try:
            import fitz as pymupdf  # type: ignore
        except ImportError:
            return 0
    ensure_dir(outdir)
    count = 0
    doc = pymupdf.open(path)
    try:
        for i, page in enumerate(doc):
            pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
            pix.save(outdir / f"{stem}-p{i + 1}.png")
            count += 1
    finally:
        doc.close()
    return count


def parse_pdf(path: Path, outdir: Path, want_pages: bool, render_stem: str | None = None) -> dict:
    pages, engine = pdf_text_pymupdf(path), "pymupdf"
    if pages is None:
        pages, engine = pdf_text_poppler(path), "pdftotext"
    if pages is None:
        raise SystemExit(
            f"读不了 {path.name}：缺少 PDF 解析能力。\n"
            "请任选一种：\n"
            "  · pip install pymupdf\n"
            "  · 或安装 poppler（macOS: brew install poppler；Ubuntu: apt install poppler-utils）"
        )
    text_len = sum(len(t.strip()) for _, t in pages)
    per_page = text_len / max(1, len(pages))
    needs_ocr = per_page < 40
    chunks = []
    for no, text in pages:
        body = text.strip()
        if body:
            chunks.append(f"<!-- p:{no} -->\n{body}")
    rendered = 0
    if want_pages:
        rendered = render_pdf_pages(path, outdir / "pages", render_stem or path.stem)
    return {
        "kind": "pdf",
        "pages": len(pages),
        "chars": text_len,
        "chars_per_page": round(per_page, 1),
        "needs_ocr": needs_ocr,
        "rendered_pages": rendered,
        "markdown": "\n\n".join(chunks),
        "engine": engine,
    }


# ------------------------------------------------------------------ DOCX
def para_text(p) -> str:
    return "".join(t.text or "" for t in p.iter(f"{W}t"))


def para_style(p) -> str:
    st = p.find(f"{W}pPr/{W}pStyle")
    return (st.get(f"{W}val") if st is not None else "") or ""


def parse_docx(path: Path) -> dict:
    with zipfile.ZipFile(path) as zf:
        try:
            info = zf.getinfo("word/document.xml")
        except KeyError:
            raise SystemExit(f"{path.name} 不是标准的 .docx（缺少 word/document.xml）")
        if info.file_size > 50 * 1024 * 1024:
            raise SystemExit(f"{path.name} 的正文 XML 超过 50 MB，已拒绝解析")
        xml = zf.read(info)
    root = ET.fromstring(xml)
    body = root.find(f"{W}body")
    lines: list[str] = []
    if body is None:
        return {"kind": "docx", "pages": 0, "chars": 0, "needs_ocr": False, "markdown": ""}
    for node in body:
        tag = node.tag
        if tag == f"{W}p":
            text = para_text(node).strip()
            if not text:
                lines.append("")
                continue
            style = para_style(node).lower()
            m = re.match(r"(?:heading|标题)\s*(\d)", style)
            if m:
                lines.append("#" * min(4, int(m.group(1))) + " " + text)
            elif style in ("title", "标题"):
                lines.append("# " + text)
            else:
                lines.append(text)
        elif tag == f"{W}tbl":
            rows = []
            for tr in node.iter(f"{W}tr"):
                cells = [para_text(tc).strip().replace("\n", " ") for tc in tr.iter(f"{W}tc")]
                if any(cells):
                    rows.append(cells)
            if rows:
                width = max(len(r) for r in rows)
                rows = [r + [""] * (width - len(r)) for r in rows]
                table = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
                table += ["| " + " | ".join(r) + " |" for r in rows[1:]]
                lines.append("\n" + "\n".join(table) + "\n")
    markdown = "\n".join(lines)
    markdown = re.sub(r"\n{3,}", "\n\n", markdown).strip()
    return {
        "kind": "docx",
        "pages": 0,
        "chars": len(markdown),
        "needs_ocr": False,
        "markdown": markdown,
    }


# ------------------------------------------------------------------ main
def normalize_markdown(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def collect_inputs(items: list[str]) -> list[Path]:
    files: list[Path] = []
    for item in items:
        p = Path(item).expanduser()
        if p.is_dir():
            for ext in (TEXT_EXT | DOCX_EXT | PDF_EXT):
                files.extend(sorted(p.rglob(f"*{ext}")))
        elif p.exists():
            files.append(p)
        else:
            print(f"跳过不存在的路径：{item}", file=sys.stderr)
    seen, out = set(), []
    for f in files:
        key = f.resolve()
        if key in seen:
            continue
        seen.add(key)
        out.append(f)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="解析 PDF / Word / Markdown 资料")
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--out", required=True, help="输出目录")
    ap.add_argument("--render-pages", action="store_true", help="PDF 每页渲染成 PNG（需要 pymupdf）")
    args = ap.parse_args(argv)

    outdir = Path(args.out).expanduser().resolve()
    ensure_dir(outdir)
    files = collect_inputs(args.inputs)
    if not files:
        raise SystemExit("没有找到可解析的文件（支持 .pdf/.docx/.md/.txt）")

    manifest = []
    used_stems: set[str] = set()
    for path in files:
        ext = path.suffix.lower()
        # 同名不同后缀（如 真题.pdf 与 真题.docx）不能互相覆盖，追加后缀区分
        out_stem = path.stem
        if out_stem in used_stems:
            out_stem = f"{path.stem}-{ext.lstrip('.')}"
            seq = 2
            while out_stem in used_stems:
                out_stem = f"{path.stem}-{ext.lstrip('.')}-{seq}"
                seq += 1
        used_stems.add(out_stem)
        try:
            if ext in PDF_EXT:
                info = parse_pdf(path, outdir, args.render_pages, out_stem)
            elif ext in DOCX_EXT:
                info = parse_docx(path)
            elif ext in TEXT_EXT:
                text = normalize_markdown(read_text_any(path))
                info = {
                    "kind": "text",
                    "pages": 0,
                    "chars": len(text),
                    "needs_ocr": False,
                    "markdown": text,
                }
            else:
                print(f"跳过不支持的格式：{path.name}", file=sys.stderr)
                continue
        except SystemExit:
            raise
        except Exception as exc:
            print(f"解析失败 {path.name}：{exc}", file=sys.stderr)
            continue

        md_path = outdir / f"{out_stem}.md"
        md_path.write_text(normalize_markdown(info.pop("markdown")), encoding="utf-8")
        entry = {
            "file": str(path),
            "name": path.name,
            "stem": out_stem,
            "out": str(md_path),
            **info,
        }
        manifest.append(entry)
        flag = "（扫描件，需 OCR）" if entry.get("needs_ocr") else ""
        print(f"✓ {path.name} → {md_path.name}  {entry.get('chars', 0)} 字 {flag}")

    (outdir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n共 {len(manifest)} 个文件，清单：{outdir / 'manifest.json'}")
    ocr = [m["name"] for m in manifest if m.get("needs_ocr")]
    if ocr:
        print("\n以下文件几乎没有文本层，需要 OCR / 视觉识别后再拆题：")
        for name in ocr:
            print("  ·", name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
