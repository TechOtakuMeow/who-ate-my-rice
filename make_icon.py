# -*- coding: utf-8 -*-
"""生成面板图标 icon.ico（纯标准库，无第三方依赖）。"""
import os
import struct
import zlib

SIZE = 64
BG = (31, 122, 95)        # 深绿底
BAR = (255, 255, 255)     # 白色柱子
RADIUS = 14


def in_round_rect(x, y, w, h, r):
    if x < 0 or y < 0 or x >= w or y >= h:
        return False
    cx = min(max(x, r), w - 1 - r)
    cy = min(max(y, r), h - 1 - r)
    dx, dy = x - cx, y - cy
    return dx * dx + dy * dy <= r * r


def make_rgba():
    px = [[(0, 0, 0, 0)] * SIZE for _ in range(SIZE)]

    for y in range(SIZE):
        for x in range(SIZE):
            if in_round_rect(x, y, SIZE, SIZE, RADIUS):
                # 轻微纵向渐变，让图标不那么平
                t = y / (SIZE - 1)
                px[y][x] = (
                    int(BG[0] * (0.88 + 0.12 * (1 - t))),
                    int(BG[1] * (0.88 + 0.12 * (1 - t))),
                    int(BG[2] * (0.88 + 0.12 * (1 - t))),
                    255,
                )

    # 三根递增柱
    bars = [(14, 8), (26, 17), (38, 26)]   # (x, 距底部高度)，递增更像增长趋势
    base_y = 48
    for bx, h in bars:
        for y in range(base_y - h, base_y + 1):
            for x in range(bx, bx + 9):
                if 0 <= x < SIZE and 0 <= y < SIZE:
                    px[y][x] = (BAR[0], BAR[1], BAR[2], 245)

    # 柱底一条淡色基线
    for x in range(12, 52):
        px[49][x] = (255, 255, 255, 90)

    return px


def png_bytes(px):
    raw = b""
    for row in px:
        raw += b"\x00" + b"".join(struct.pack("BBBB", *p) for p in row)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def ico_bytes(png):
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack("<BBBBHHII", SIZE, SIZE, 0, 0, 1, 32, len(png), 22)
    return header + entry + png


def main():
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")
    data = ico_bytes(png_bytes(make_rgba()))
    with open(out, "wb") as f:
        f.write(data)
    print("icon written: %s (%d bytes)" % (out, len(data)))


if __name__ == "__main__":
    main()
