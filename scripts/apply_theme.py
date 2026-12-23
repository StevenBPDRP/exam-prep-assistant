#!/usr/bin/env python3
"""生成 web/theme.css —— 只用一个主色就能推出整套配色。

用法：
  python3 apply_theme.py <项目目录> --preset blue-white
  python3 apply_theme.py <项目目录> --brand "#7a1f5c"
  python3 apply_theme.py <项目目录> --brand "#0e7490" --dark
  python3 apply_theme.py <项目目录> --json '{"blue":"#1657c8","canvas":"#f4f1ea"}'

预设：blue-white（默认）/ scholar-green / ink-night / amber-warm / violet / slate
"""
from __future__ import annotations

import argparse
import colorsys
import json
import re
import sys
from pathlib import Path

from common import ensure_dir

PRESETS = {
    "blue-white": {"brand": "#1657c8"},
    "scholar-green": {"brand": "#1f6b4f"},
    "ink-night": {"brand": "#4c8dff", "dark": True},
    "amber-warm": {"brand": "#b45309"},
    "violet": {"brand": "#6d28d9"},
    "slate": {"brand": "#35506b"},
}



def hex_to_rgb(value: str):
    value = value.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    if len(value) != 6:
        raise ValueError(f"颜色格式不对：{value}")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, round(c))):02x}" for c in rgb)


def shift(hex_color: str, lightness_delta: float = 0.0, sat_delta: float = 0.0) -> str:
    r, g, b = hex_to_rgb(hex_color)
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    l = max(0.0, min(1.0, l + lightness_delta))
    s = max(0.0, min(1.0, s + sat_delta))
    r, g, b = colorsys.hls_to_rgb(h, l, s)
    return rgb_to_hex((r * 255, g * 255, b * 255))


def mix(hex_a: str, hex_b: str, ratio: float) -> str:
    a = hex_to_rgb(hex_a)
    b = hex_to_rgb(hex_b)
    return rgb_to_hex(tuple(a[i] * (1 - ratio) + b[i] * ratio for i in range(3)))


def build_palette(brand: str, dark: bool = False, overrides: dict | None = None) -> dict:
    brand = brand if brand.startswith("#") else "#" + brand
    white, black = "#ffffff", "#0b1220"
    if dark:
        palette = {
            "blue": brand,
            "blue-deep": shift(brand, 0.06),
            "blue-ink": shift(brand, 0.16, -0.05),
            "blue-soft": mix(brand, "#0b1220", 0.82),
            "blue-line": mix(brand, "#0b1220", 0.62),
            "canvas": "#0e1521",
            "paper": "#141d2b",
            "panel": "#182334",
            "line": "#26344a",
            "line-strong": "#33455f",
            "text": "#e6edf7",
            "muted": "#9aa9bf",
            "muted-2": "#74849b",
            "green": "#3fbf87",
            "green-soft": "#12291f",
            "green-line": "#26543f",
            "red": "#e5786d",
            "red-soft": "#2a1614",
            "red-line": "#5a2c27",
            "amber": "#e0b25c",
            "amber-soft": "#2a2314",
            "amber-line": "#5c4a25",
            "shadow": "0 10px 28px rgba(0,0,0,.42)",
        }
    else:
        palette = {
            "blue": brand,
            "blue-deep": shift(brand, -0.09, 0.05),
            "blue-ink": shift(brand, -0.17, 0.02),
            "blue-soft": mix(brand, white, 0.90),
            "blue-line": mix(brand, white, 0.68),
            "canvas": mix(brand, white, 0.965),
            "paper": "#ffffff",
            "panel": mix(brand, white, 0.982),
            "line": mix(brand, "#8fa3bd", 0.80),
            "line-strong": mix(brand, "#8fa3bd", 0.58),
            "text": "#15243b",
            "muted": "#6c7c94",
            "muted-2": "#8c9ab0",
            "green": "#177b50",
            "green-soft": "#eef8f2",
            "green-line": "#b7dec7",
            "red": "#b02a24",
            "red-soft": "#fdf1f0",
            "red-line": "#efc0bc",
            "amber": "#956200",
            "amber-soft": "#fff8e8",
            "amber-line": "#f0d69b",
            "shadow": "0 10px 28px rgba(16,45,84,.08)",
        }
    # 让 canvas / panel 带一点主色倾向，避免灰底发脏
    # mix(a,b,r) = a*(1-r)+b*r，因此 b（浅底）要占大头
    if not dark:
        palette["canvas"] = mix(brand, palette["canvas"], 0.97)
        palette["panel"] = mix(brand, palette["panel"], 0.985)
    if overrides:
        for k, v in overrides.items():
            key = k.replace("_", "-")
            if key in palette:
                palette[key] = v
    return palette


def render_css(palette: dict, note: str) -> str:
    lines = [
        "/* 主题变量：由 scripts/apply_theme.py 生成，改这里会被覆盖。 */",
        f"/* {note} */",
        ":root{",
    ]
    for key, value in palette.items():
        lines.append(f"  --{key}:{value};")
    lines.append("}")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成主题配色")
    ap.add_argument("project")
    ap.add_argument("--preset", default="blue-white", choices=sorted(PRESETS))
    ap.add_argument("--brand", default=None, help="自定义主色，如 #1657c8")
    ap.add_argument("--dark", action="store_true", help="深色底")
    ap.add_argument("--json", default=None, help="直接覆盖若干变量，JSON 对象")
    args = ap.parse_args(argv)

    try:
        overrides = json.loads(args.json) if args.json else {}
    except json.JSONDecodeError as exc:
        raise SystemExit(f"--json 不是合法 JSON：{exc}")
    if not isinstance(overrides, dict):
        raise SystemExit("--json 必须是 JSON 对象")
    clean_overrides = {}
    for key, value in overrides.items():
        text = str(value).strip()
        if not text or re.search(r"[;{}<>\r\n]", text):
            raise SystemExit(f"颜色覆盖值不合法：{key}")
        clean_overrides[str(key)] = text
    overrides = clean_overrides
    preset = PRESETS[args.preset]
    brand = args.brand or preset["brand"]
    dark = args.dark or bool(preset.get("dark"))
    palette = build_palette(brand, dark=dark, overrides=overrides)

    target = Path(args.project).expanduser().resolve() / "web" / "theme.css"
    ensure_dir(target.parent)
    note = f"主色 {brand}｜{'深色' if dark else '浅色'}｜预设 {args.preset if not args.brand else 'custom'}"
    target.write_text(render_css(palette, note), encoding="utf-8")
    print(f"主题已写入 {target}")
    print(note)
    return 0


if __name__ == "__main__":
    sys.exit(main())
