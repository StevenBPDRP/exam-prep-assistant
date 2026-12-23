#!/usr/bin/env python3
"""生成应用图标：PNG / ICNS(macOS) / ICO(Windows) / favicon.svg，全部零依赖。

用法：
  python3 make_icon.py --out <项目目录>/assets/icon --brand "#1657c8" --mark random
  python3 make_icon.py --out ... --logo 客户logo.png      # 有 logo 就转成图标
  python3 make_icon.py --out ... --mark book --bg "#0a2d6b"

mark 可选：bars / book / check / grid / stack / target / random
用户 logo 会优先用 sips(macOS)、magick、convert、ffmpeg 转成 PNG；
都没有时会退回自动生成的图标并给出提示。
"""
from __future__ import annotations

import argparse
import math
import random
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

from common import ensure_dir

MARKS = ["bars", "book", "check", "grid", "stack", "target"]


# ------------------------------------------------------------------ 颜色

def hex_to_rgba(value: str, alpha: int = 255):
    value = value.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    if len(value) not in (6, 8):
        raise ValueError(f"颜色格式不对：{value}")
    r, g, b = (int(value[i:i + 2], 16) for i in (0, 2, 4))
    a = int(value[6:8], 16) if len(value) == 8 else alpha
    return (r, g, b, a)


def luma(rgba) -> float:
    r, g, b = rgba[0] / 255, rgba[1] / 255, rgba[2] / 255
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


# ------------------------------------------------------------------ 光栅
class Canvas:
    """超采样绘制 + 盒式降采样，足以画几何图形。"""

    def __init__(self, size: int, ss: int = 3, unit: float = 1.0):
        self.size = size
        self.ss = ss
        # unit=size 时，图元坐标按 0~1 归一化传入
        self.unit = unit
        self.w = size * ss
        self.h = size * ss
        self.buf = bytearray(self.w * self.h * 4)

    def _blend(self, x: int, y: int, color):
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = (y * self.w + x) * 4
        a = color[3] / 255
        if a >= 0.999:
            self.buf[i:i + 4] = bytes((color[0], color[1], color[2], 255))
            return
        dst_a = self.buf[i + 3] / 255
        out_a = a + dst_a * (1 - a)
        if out_a <= 0:
            return
        for c in range(3):
            src = color[c] / 255
            dst = self.buf[i + c] / 255
            self.buf[i + c] = int(round((src * a + dst * dst_a * (1 - a)) / out_a * 255))
        self.buf[i + 3] = int(round(out_a * 255))

    # -- 图元 ------------------------------------------------------
    def rounded_rect(self, x0, y0, x1, y1, radius, color):
        u = self.unit
        x0, y0, x1, y1, radius = x0 * u, y0 * u, x1 * u, y1 * u, radius * u
        s = self.ss
        x0, y0, x1, y1, radius = x0 * s, y0 * s, x1 * s, y1 * s, radius * s
        radius = min(radius, (x1 - x0) / 2, (y1 - y0) / 2)
        for py in range(int(math.floor(y0)), int(math.ceil(y1))):
            for px in range(int(math.floor(x0)), int(math.ceil(x1))):
                cx = min(max(px + 0.5, x0 + radius), x1 - radius)
                cy = min(max(py + 0.5, y0 + radius), y1 - radius)
                if (px + 0.5 - cx) ** 2 + (py + 0.5 - cy) ** 2 <= radius ** 2 + 1e-6:
                    self._blend(px, py, color)

    def circle(self, cx, cy, r, color):
        u = self.unit
        cx, cy, r = cx * u, cy * u, r * u
        s = self.ss
        cx, cy, r = cx * s, cy * s, r * s
        for py in range(int(math.floor(cy - r)), int(math.ceil(cy + r))):
            for px in range(int(math.floor(cx - r)), int(math.ceil(cx + r))):
                if (px + 0.5 - cx) ** 2 + (py + 0.5 - cy) ** 2 <= r * r:
                    self._blend(px, py, color)

    def ring(self, cx, cy, r, width, color):
        u = self.unit
        cx, cy, r, width = cx * u, cy * u, r * u, width * u
        s = self.ss
        cx, cy, r, width = cx * s, cy * s, r * s, width * s
        outer, inner = r + width / 2, max(0.0, r - width / 2)
        for py in range(int(math.floor(cy - outer)), int(math.ceil(cy + outer))):
            for px in range(int(math.floor(cx - outer)), int(math.ceil(cx + outer))):
                d = math.hypot(px + 0.5 - cx, py + 0.5 - cy)
                if inner <= d <= outer:
                    self._blend(px, py, color)

    def thick_line(self, x0, y0, x1, y1, width, color, round_cap=True):
        u = self.unit
        x0, y0, x1, y1, width = x0 * u, y0 * u, x1 * u, y1 * u, width * u
        s = self.ss
        x0, y0, x1, y1, width = x0 * s, y0 * s, x1 * s, y1 * s, width * s
        half = width / 2
        minx = int(math.floor(min(x0, x1) - half - 1))
        maxx = int(math.ceil(max(x0, x1) + half + 1))
        miny = int(math.floor(min(y0, y1) - half - 1))
        maxy = int(math.ceil(max(y0, y1) + half + 1))
        dx, dy = x1 - x0, y1 - y0
        length_sq = dx * dx + dy * dy or 1.0
        for py in range(miny, maxy):
            for px in range(minx, maxx):
                tx = ((px + 0.5 - x0) * dx + (py + 0.5 - y0) * dy) / length_sq
                tx = max(0.0, min(1.0, tx))
                nx, ny = x0 + tx * dx, y0 + tx * dy
                if math.hypot(px + 0.5 - nx, py + 0.5 - ny) <= half:
                    self._blend(px, py, color)
        if round_cap:
            self.circle(x0 / s / self.unit, y0 / s / self.unit, half / s / self.unit, color)
            self.circle(x1 / s / self.unit, y1 / s / self.unit, half / s / self.unit, color)

    # -- 输出 ------------------------------------------------------
    def downsample(self) -> bytes:
        s, size = self.ss, self.size
        out = bytearray(size * size * 4)
        n = s * s
        for y in range(size):
            for x in range(size):
                r = g = b = a = 0
                for dy in range(s):
                    base = ((y * s + dy) * self.w + x * s) * 4
                    for dx in range(s):
                        i = base + dx * 4
                        r += self.buf[i]
                        g += self.buf[i + 1]
                        b += self.buf[i + 2]
                        a += self.buf[i + 3]
                o = (y * size + x) * 4
                out[o] = r // n
                out[o + 1] = g // n
                out[o + 2] = b // n
                out[o + 3] = a // n
        return bytes(out)


def write_png(path: Path, size: int, rgba: bytes) -> None:
    raw = bytearray()
    stride = size * 4
    for y in range(size):
        raw.append(0)
        raw.extend(rgba[y * stride:(y + 1) * stride])

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    path.write_bytes(png)


def resize_rgba(rgba: bytes, src: int, dst: int) -> bytes:
    out = bytearray(dst * dst * 4)
    scale = src / dst
    for y in range(dst):
        y0 = int(y * scale)
        y1 = max(y0 + 1, int((y + 1) * scale))
        for x in range(dst):
            x0 = int(x * scale)
            x1 = max(x0 + 1, int((x + 1) * scale))
            r = g = b = a = 0
            n = 0
            for sy in range(y0, min(y1, src)):
                base = (sy * src) * 4
                for sx in range(x0, min(x1, src)):
                    i = base + sx * 4
                    r += rgba[i]
                    g += rgba[i + 1]
                    b += rgba[i + 2]
                    a += rgba[i + 3]
                    n += 1
            o = (y * dst + x) * 4
            out[o] = r // n
            out[o + 1] = g // n
            out[o + 2] = b // n
            out[o + 3] = a // n
    return bytes(out)


# ------------------------------------------------------------------ 图案
def draw_mark(c: Canvas, mark: str, ink, accent, size: int):
    """所有坐标按 0~1 比例给，方便换尺寸。"""
    if mark == "bars":
        for w, oy in ((0.50, 0.315), (0.50, 0.445), (0.50, 0.575)):
            c.rounded_rect(0.25, oy, 0.25 + w, oy + 0.078, 0.039, ink)
        c.rounded_rect(0.25, 0.315, 0.38, 0.393, 0.039, accent)
        c.rounded_rect(0.25, 0.445, 0.46, 0.523, 0.039, accent)
    elif mark == "book":
        c.rounded_rect(0.20, 0.27, 0.48, 0.73, 0.05, ink)
        c.rounded_rect(0.52, 0.27, 0.80, 0.73, 0.05, accent)
        c.rounded_rect(0.475, 0.27, 0.525, 0.73, 0.012, ink)
    elif mark == "check":
        c.ring(0.5, 0.5, 0.27, 0.075, ink)
        c.thick_line(0.355, 0.505, 0.465, 0.615, 0.075, accent)
        c.thick_line(0.465, 0.615, 0.655, 0.395, 0.075, accent)
    elif mark == "grid":
        c.rounded_rect(0.24, 0.24, 0.475, 0.475, 0.04, ink)
        c.rounded_rect(0.525, 0.24, 0.76, 0.475, 0.04, accent)
        c.rounded_rect(0.24, 0.525, 0.475, 0.76, 0.04, accent)
        c.rounded_rect(0.525, 0.525, 0.76, 0.76, 0.04, ink)
    elif mark == "stack":
        c.rounded_rect(0.20, 0.30, 0.80, 0.245 + 0.115, 0.045, accent)
        c.rounded_rect(0.235, 0.435, 0.765, 0.545, 0.045, ink)
        c.rounded_rect(0.27, 0.57, 0.73, 0.68, 0.045, accent)
        c.rounded_rect(0.305, 0.705, 0.695, 0.815, 0.045, ink)
    elif mark == "target":
        c.ring(0.5, 0.5, 0.30, 0.055, ink)
        c.ring(0.5, 0.5, 0.175, 0.05, accent)
        c.circle(0.5, 0.5, 0.055, ink)
    else:
        draw_mark(c, random.choice(MARKS), ink, accent, size)


def build_icon(size: int, brand: str, bg: str | None, mark: str) -> bytes:
    c = Canvas(size, unit=size)
    brand_rgba = hex_to_rgba(brand)
    bg_rgba = hex_to_rgba(bg) if bg else brand_rgba
    ink = (255, 255, 255, 255) if luma(bg_rgba) < 0.62 else (255, 255, 255, 255)
    if luma(bg_rgba) >= 0.72:
        ink = hex_to_rgba("#10243d")
    accent = (255, 255, 255, 210) if ink[0] > 200 else hex_to_rgba(brand)
    c.rounded_rect(0, 0, 1, 1, 0.235, bg_rgba)
    draw_mark(c, mark, ink, accent, size)
    return c.downsample()


# ------------------------------------------------------------------ 容器
def write_icns(path: Path, pngs: dict) -> None:
    entries = [
        (b"ic10", 1024), (b"ic09", 512), (b"ic14", 512), (b"ic08", 256),
        (b"ic13", 256), (b"ic07", 128), (b"icp6", 64), (b"icp5", 32), (b"icp4", 16),
    ]
    body = b""
    for tag, size in entries:
        data = pngs.get(size)
        if not data:
            continue
        body += tag + struct.pack(">I", len(data) + 8) + data
    payload = b"icns" + struct.pack(">I", len(body) + 8) + body
    path.write_bytes(payload)


def write_ico(path: Path, pngs: dict) -> None:
    sizes = [s for s in (256, 128, 64, 48, 32, 16) if s in pngs]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries, blobs = b"", b""
    for size in sizes:
        data = pngs[size]
        entries += struct.pack(
            "<BBBBHHII",
            0 if size >= 256 else size,
            0 if size >= 256 else size,
            0, 0, 1, 32, len(data), offset,
        )
        blobs += data
        offset += len(data)
    path.write_bytes(header + entries + blobs)


FAVICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="15" fill="{bg}"/>
  <g fill="{ink}">
    <rect x="16" y="23" width="32" height="5" rx="2.5"/>
    <rect x="16" y="31.5" width="24" height="5" rx="2.5" opacity=".82"/>
    <rect x="16" y="40" width="16" height="5" rx="2.5"/>
  </g>
</svg>
"""


def try_convert_logo(logo: Path, out: Path, size: int) -> Path | None:
    """把用户 logo 转成指定尺寸 PNG，失败返回 None。"""
    target = out / f"logo-{size}.png"
    tools = []
    if shutil.which("sips"):
        tools.append(["sips", "-Z", str(size), str(logo), "--out", str(target)])
    if shutil.which("magick"):
        tools.append(["magick", str(logo), "-resize", f"{size}x{size}", str(target)])
    if shutil.which("convert"):
        tools.append(["convert", str(logo), "-resize", f"{size}x{size}", str(target)])
    if shutil.which("ffmpeg"):
        tools.append(["ffmpeg", "-y", "-loglevel", "error", "-i", str(logo),
                      "-vf", f"scale={size}:{size}", str(target)])
    for cmd in tools:
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=90)
        except Exception:
            continue
        if r.returncode == 0 and target.exists() and target.stat().st_size > 0:
            return target
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成应用图标")
    ap.add_argument("--out", required=True, help="图标输出目录")
    ap.add_argument("--brand", default="#1657c8", help="主色")
    ap.add_argument("--bg", default=None, help="底板颜色（默认同主色）")
    ap.add_argument("--mark", default="random", choices=MARKS + ["random"])
    ap.add_argument("--logo", default=None, help="用户提供的 logo 文件")
    ap.add_argument("--seed", type=int, default=None, help="固定随机图案")
    args = ap.parse_args(argv)

    out = Path(args.out).expanduser().resolve()
    ensure_dir(out)
    mark = args.mark
    if mark == "random":
        random.seed(args.seed if args.seed is not None else None)
        mark = random.choice(MARKS)

    source = "generated"
    pngs: dict = {}
    if args.logo:
        logo = Path(args.logo).expanduser()
        if not logo.exists():
            print(f"找不到 logo 文件：{logo}，改用自动生成图标", file=sys.stderr)
        else:
            base = try_convert_logo(logo, out, 1024)
            if base:
                source = "logo"
                data1024 = base.read_bytes()
                for size in (1024, 512, 256, 128, 64, 48, 32, 16):
                    target = out / f"icon-{size}.png"
                    if size == 1024:
                        target.write_bytes(data1024)
                    else:
                        conv = try_convert_logo(logo, out, size)
                        target.write_bytes(conv.read_bytes() if conv else data1024)
                    pngs[size] = target.read_bytes()
                (out / "icon.png").write_bytes(data1024)
                # Remove intermediate logo-*.png files; only icon-* assets are public.
                for temp in out.glob("logo-*.png"):
                    try:
                        temp.unlink()
                    except OSError:
                        pass
                print(f"已用用户 logo 生成图标：{out}")
            else:
                print("没有可用的图片转换工具（sips/magick/convert/ffmpeg），改用自动生成图标", file=sys.stderr)

    if source == "generated":
        # Draw once at 1024 and downsample for consistent output across sizes.
        rgba1024 = build_icon(1024, args.brand, args.bg, mark)
        for size in (1024, 512, 256, 128, 64, 48, 32, 16):
            rgba = rgba1024 if size == 1024 else resize_rgba(rgba1024, 1024, size)
            path = out / f"icon-{size}.png"
            write_png(path, size, rgba)
            pngs[size] = path.read_bytes()
        (out / "icon.png").write_bytes(pngs[1024])
        print(f"已生成图标：{out}（图案 {mark}）")

    write_icns(out / "icon.icns", pngs)
    write_ico(out / "icon.ico", pngs)
    print("已生成 icon.icns / icon.ico")

    bg = args.bg or args.brand
    ink = "#10243d" if luma(hex_to_rgba(bg)) >= 0.72 else "#ffffff"
    (out / "favicon.svg").write_text(FAVICON.format(bg=bg, ink=ink), encoding="utf-8")
    print("已生成 favicon.svg")
    return 0


if __name__ == "__main__":
    sys.exit(main())
