"""Shared helpers for Exam Prep Assistant build scripts."""
from __future__ import annotations

import json
import os
from pathlib import Path


def ensure_dir(path) -> Path:
    """Create a directory if needed and return it as a Path."""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def read_json(path, default=None):
    """Read JSON with a caller-supplied fallback value."""
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8-sig"))


def write_json(path, payload, *, indent: int = 2, ensure_ascii: bool = False) -> Path:
    """Write UTF-8 JSON with a trailing newline."""
    p = Path(path)
    ensure_dir(p.parent)
    p.write_text(
        json.dumps(payload, ensure_ascii=ensure_ascii, indent=indent) + "\n",
        encoding="utf-8",
    )
    return p


def validate_app_name(value: str, fallback: str = "备考小助手") -> str:
    """Validate a display name that is also used as a cross-platform path segment."""
    name = (value or fallback).strip()
    if not name:
        name = fallback
    if len(name) > 80:
        raise ValueError("应用名称不能超过 80 个字符")
    if any(ord(ch) < 32 or ch in '/\\:*?"<>|' for ch in name):
        raise ValueError("应用名称不能包含路径分隔符、控制字符或 : * ? \" < > |")
    return name


def utf8_env() -> dict:
    """Return an environment that keeps subprocess output UTF-8 on all platforms."""
    env = os.environ.copy()
    env.setdefault("PYTHONUTF8", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    return env
