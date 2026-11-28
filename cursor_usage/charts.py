"""Pure-Python PNG chart helpers for xbar `image=` payloads."""

from __future__ import annotations

import base64
import struct
import zlib
from typing import Iterable, Sequence


Color = tuple[int, int, int, int]

BG = (18, 22, 28, 255)
GRID = (42, 48, 58, 255)
CURSOR_COLOR = (88, 166, 255, 255)
OTHER_COLOR = (126, 231, 135, 255)
MUTED = (140, 150, 165, 255)
WHITE = (230, 235, 242, 255)
ACCENT = (255, 179, 71, 255)


def _png(width: int, height: int, rgba: bytes) -> bytes:
    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        start = y * stride
        raw.extend(rgba[start : start + stride])

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def _new_canvas(width: int, height: int, fill: Color = BG) -> bytearray:
    pixel = bytes(fill)
    return bytearray(pixel * (width * height))


def _set(px: bytearray, width: int, x: int, y: int, color: Color) -> None:
    if x < 0 or y < 0 or x >= width:
        return
    height = len(px) // (width * 4)
    if y >= height:
        return
    i = (y * width + x) * 4
    px[i : i + 4] = bytes(color)


def _fill_rect(
    px: bytearray,
    width: int,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    color: Color,
) -> None:
    for y in range(max(0, y0), y1):
        for x in range(max(0, x0), x1):
            _set(px, width, x, y, color)


def _hline(px: bytearray, width: int, y: int, x0: int, x1: int, color: Color) -> None:
    for x in range(x0, x1 + 1):
        _set(px, width, x, y, color)


def _vline(px: bytearray, width: int, x: int, y0: int, y1: int, color: Color) -> None:
    for y in range(y0, y1 + 1):
        _set(px, width, x, y, color)


# Compact 3x5 digit/letter glyphs for chart labels (uppercase + digits + symbols).
_GLYPHS: dict[str, tuple[str, ...]] = {
    " ": ("000", "000", "000", "000", "000"),
    "-": ("000", "000", "111", "000", "000"),
    "%": ("101", "001", "010", "100", "101"),
    ".": ("000", "000", "000", "000", "010"),
    "/": ("001", "001", "010", "100", "100"),
    ":": ("000", "010", "000", "010", "000"),
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "010", "010", "010"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
    "A": ("010", "101", "111", "101", "101"),
    "B": ("110", "101", "110", "101", "110"),
    "C": ("011", "100", "100", "100", "011"),
    "D": ("110", "101", "101", "101", "110"),
    "E": ("111", "100", "110", "100", "111"),
    "F": ("111", "100", "110", "100", "100"),
    "G": ("011", "100", "101", "101", "011"),
    "H": ("101", "101", "111", "101", "101"),
    "I": ("111", "010", "010", "010", "111"),
    "K": ("101", "101", "110", "101", "101"),
    "L": ("100", "100", "100", "100", "111"),
    "M": ("101", "111", "111", "101", "101"),
    "N": ("101", "111", "111", "111", "101"),
    "O": ("010", "101", "101", "101", "010"),
    "P": ("110", "101", "110", "100", "100"),
    "R": ("110", "101", "110", "101", "101"),
    "S": ("011", "100", "010", "001", "110"),
    "T": ("111", "010", "010", "010", "010"),
    "U": ("101", "101", "101", "101", "111"),
    "V": ("101", "101", "101", "101", "010"),
    "W": ("101", "101", "111", "111", "101"),
    "Y": ("101", "101", "010", "010", "010"),
}


def _draw_text(
    px: bytearray,
    width: int,
    x: int,
    y: int,
    text: str,
    color: Color = WHITE,
    scale: int = 1,
) -> None:
    cursor = x
    for ch in text.upper():
        glyph = _GLYPHS.get(ch, _GLYPHS[" "])
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit != "1":
                    continue
                for sy in range(scale):
                    for sx in range(scale):
                        _set(px, width, cursor + gx * scale + sx, y + gy * scale + sy, color)
        cursor += (3 * scale) + scale


def encode_png_base64(png: bytes) -> str:
    return base64.b64encode(png).decode("ascii")


def stacked_daily_chart(
    dates: Sequence[str],
    cursor_values: Sequence[int],
    other_values: Sequence[int],
    *,
    width: int = 360,
    height: int = 140,
) -> str:
    """Return base64 PNG of stacked daily Cursor/Other token bars."""
    px = _new_canvas(width, height)
    left, right, top, bottom = 36, width - 12, 18, height - 22
    chart_w = max(1, right - left)
    chart_h = max(1, bottom - top)

    _fill_rect(px, width, 0, 0, width, height, BG)
    _draw_text(px, width, 8, 4, "DAILY TOKENS", MUTED, scale=1)

    totals = [c + o for c, o in zip(cursor_values, other_values)]
    peak = max(totals) if totals else 1
    peak = max(peak, 1)

    # Grid lines
    for frac in (0.0, 0.5, 1.0):
        y = bottom - int(chart_h * frac)
        _hline(px, width, y, left, right, GRID)

    n = max(1, len(dates))
    gap = 2 if n > 20 else 3
    bar_w = max(2, (chart_w - gap * (n + 1)) // n)

    for index, (cursor, other) in enumerate(zip(cursor_values, other_values)):
        x = left + gap + index * (bar_w + gap)
        other_h = int(chart_h * (other / peak))
        cursor_h = int(chart_h * (cursor / peak))
        y = bottom
        if other_h:
            _fill_rect(px, width, x, y - other_h, x + bar_w, y, OTHER_COLOR)
            y -= other_h
        if cursor_h:
            _fill_rect(px, width, x, y - cursor_h, x + bar_w, y, CURSOR_COLOR)

    # Legend
    _fill_rect(px, width, left, height - 14, left + 8, height - 6, CURSOR_COLOR)
    _draw_text(px, width, left + 12, height - 14, "CURSOR", MUTED)
    _fill_rect(px, width, left + 70, height - 14, left + 78, height - 6, OTHER_COLOR)
    _draw_text(px, width, left + 82, height - 14, "OTHER", MUTED)

    if dates:
        _draw_text(px, width, left, bottom + 4, dates[0][5:], MUTED)
        _draw_text(px, width, right - 40, bottom + 4, dates[-1][5:], MUTED)

    return encode_png_base64(_png(width, height, bytes(px)))


def pool_share_chart(
    cursor_tokens: int,
    other_tokens: int,
    *,
    width: int = 360,
    height: int = 72,
) -> str:
    """Horizontal stacked bar for Cursor vs Other token share."""
    px = _new_canvas(width, height)
    _fill_rect(px, width, 0, 0, width, height, BG)
    _draw_text(px, width, 8, 6, "TOKEN SHARE THIS CYCLE", MUTED)

    total = max(1, cursor_tokens + other_tokens)
    left, right, top, bottom = 12, width - 12, 28, 48
    bar_w = right - left
    cursor_w = int(bar_w * (cursor_tokens / total))
    _fill_rect(px, width, left, top, left + cursor_w, bottom, CURSOR_COLOR)
    _fill_rect(px, width, left + cursor_w, top, right, bottom, OTHER_COLOR)

    cursor_pct = 100.0 * cursor_tokens / total
    other_pct = 100.0 * other_tokens / total
    _draw_text(
        px,
        width,
        12,
        54,
        f"CURSOR {cursor_pct:0.0f}%   OTHER {other_pct:0.0f}%",
        WHITE,
    )
    return encode_png_base64(_png(width, height, bytes(px)))


def usage_gauge_chart(
    cursor_percent: float,
    other_percent: float,
    total_percent: float,
    *,
    width: int = 360,
    height: int = 96,
) -> str:
    px = _new_canvas(width, height)
    _fill_rect(px, width, 0, 0, width, height, BG)
    _draw_text(px, width, 8, 6, "PLAN USAGE %", MUTED)

    rows = (
        ("CURSOR MODELS", cursor_percent, CURSOR_COLOR),
        ("OTHER MODELS", other_percent, OTHER_COLOR),
        ("TOTAL", total_percent, ACCENT),
    )
    left, right = 12, width - 12
    for index, (label, value, color) in enumerate(rows):
        y = 24 + index * 22
        _draw_text(px, width, left, y, label, MUTED)
        track_y = y + 10
        _fill_rect(px, width, left, track_y, right, track_y + 6, GRID)
        fill = int((right - left) * min(1.0, max(0.0, value / 100.0)))
        _fill_rect(px, width, left, track_y, left + fill, track_y + 6, color)
        _draw_text(px, width, right - 36, y, f"{value:0.0f}%", WHITE)

    return encode_png_base64(_png(width, height, bytes(px)))


def model_bars_chart(
    labels: Sequence[str],
    values: Sequence[int],
    *,
    width: int = 360,
    height: int | None = None,
) -> str:
    n = len(labels)
    row_h = 16
    chart_height = height or max(72, 28 + n * row_h)
    px = _new_canvas(width, chart_height)
    _fill_rect(px, width, 0, 0, width, chart_height, BG)
    _draw_text(px, width, 8, 6, "TOP MODELS BY TOKENS", MUTED)

    peak = max(values) if values else 1
    peak = max(peak, 1)
    left, right = 12, width - 12
    for index, (label, value) in enumerate(zip(labels, values)):
        y = 24 + index * row_h
        _draw_text(px, width, left, y, label[:18], MUTED)
        bar_left = left + 120
        track_y = y + 2
        _fill_rect(px, width, bar_left, track_y, right, track_y + 8, GRID)
        fill = int((right - bar_left) * (value / peak))
        color = CURSOR_COLOR if "composer" in label.lower() or "grok" in label.lower() or label.lower() == "auto" else OTHER_COLOR
        _fill_rect(px, width, bar_left, track_y, bar_left + fill, track_y + 8, color)

    return encode_png_base64(_png(width, chart_height, bytes(px)))


def sparkline(values: Iterable[int], width: int = 24) -> str:
    data = list(values)
    if not data:
        return "·" * width
    peak = max(data) or 1
    blocks = "▁▂▃▄▅▆▇█"
    out = []
    for value in data[-width:]:
        idx = int((len(blocks) - 1) * (value / peak))
        out.append(blocks[idx])
    return "".join(out)
