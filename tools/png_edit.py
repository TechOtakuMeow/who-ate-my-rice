# -*- coding: utf-8 -*-
# 白饭账本 · who-ate-my-rice
# Copyright (C) 2026 TechOtakuMeow
# SPDX-License-Identifier: GPL-3.0-or-later

"""读 PNG、改像素、重新编码。纯标准库，不依赖 PIL。

用来微调生图产出的图标：形状满意但颜色不对时，直接改像素比重生成可靠。

    python tools/png_edit.py info <file.png>
    python tools/png_edit.py recolor <src.png> <dst.png> --map "#1a2f4e=#ffffff"
"""
import struct
import sys
import zlib


def read_png(path):
    """返回 (宽, 高, 每像素字节数, 像素字节数组)。支持颜色类型 2(RGB) 和 6(RGBA)。"""
    data = open(path, "rb").read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("不是 PNG 文件")
    pos = 8
    w = h = bd = ct = None
    idat = b""
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        if tag == b"IHDR":
            w, h, bd, ct = struct.unpack(">IIBB", chunk[:10])
            if bd != 8 or ct not in (2, 6):
                raise ValueError("只支持 8 位 RGB/RGBA，当前 位深%d 类型%d" % (bd, ct))
        elif tag == b"IDAT":
            idat += chunk
        elif tag == b"IEND":
            break
        pos += 12 + length

    raw = zlib.decompress(idat)
    bpp = 3 if ct == 2 else 4
    stride = w * bpp
    out = bytearray(w * h * bpp)

    prev = bytearray(stride)
    p = 0
    for y in range(h):
        ftype = raw[p]; p += 1
        line = bytearray(raw[p:p + stride]); p += stride
        if ftype == 1:                       # Sub
            for i in range(bpp, stride):
                line[i] = (line[i] + line[i - bpp]) & 0xFF
        elif ftype == 2:                     # Up
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ftype == 3:                     # Average
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:                     # Paeth
            for i in range(stride):
                a = line[i - bpp] if i >= bpp else 0
                b = prev[i]
                c = prev[i - bpp] if i >= bpp else 0
                pp = a + b - c
                pa, pb, pc = abs(pp - a), abs(pp - b), abs(pp - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        out[y * stride:(y + 1) * stride] = line
        prev = line

    return w, h, bpp, out


def write_png(path, w, h, bpp, pixels):
    ct = 2 if bpp == 3 else 6
    stride = w * bpp
    raw = b"".join(b"\x00" + bytes(pixels[y * stride:(y + 1) * stride]) for y in range(h))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, ct, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def color_stats(w, h, bpp, px, top=12):
    """统计出现最多的颜色，返回 [(rgb, 占比)]。"""
    from collections import Counter
    c = Counter()
    for i in range(0, len(px), bpp):
        c[(px[i], px[i + 1], px[i + 2])] += 1
    total = w * h
    return [(rgb, n / total) for rgb, n in c.most_common(top)]


def parse_hex(s):
    s = s.lstrip("#")
    return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def recolor(w, h, bpp, px, mapping, tol=12):
    """把接近 src 的颜色换成 dst。tol 是每通道允许的偏差。"""
    changed = 0
    for i in range(0, len(px), bpp):
        r, g, b = px[i], px[i + 1], px[i + 2]
        for (sr, sg, sb), (dr, dg, db) in mapping:
            if abs(r - sr) <= tol and abs(g - sg) <= tol and abs(b - sb) <= tol:
                px[i], px[i + 1], px[i + 2] = dr, dg, db
                changed += 1
                break
    return changed


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    cmd = sys.argv[1]

    if cmd == "info":
        w, h, bpp, px = read_png(sys.argv[2])
        print("%dx%d, %d 通道" % (w, h, bpp))
        print("\n出现最多的颜色：")
        for rgb, ratio in color_stats(w, h, bpp, px):
            print("  #%02x%02x%02x  %5.2f%%" % (rgb[0], rgb[1], rgb[2], ratio * 100))
        return 0

    if cmd == "recolor":
        src, dst = sys.argv[2], sys.argv[3]
        mapping = []
        tol = 12
        args = sys.argv[4:]
        i = 0
        while i < len(args):
            if args[i] == "--map":
                a, b = args[i + 1].split("=")
                mapping.append((parse_hex(a), parse_hex(b)))
                i += 2
            elif args[i] == "--tol":
                tol = int(args[i + 1]); i += 2
            else:
                i += 1
        w, h, bpp, px = read_png(src)
        n = recolor(w, h, bpp, px, mapping, tol)
        write_png(dst, w, h, bpp, px)
        print("改了 %d 个像素，写入 %s" % (n, dst))
        return 0

    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main())
