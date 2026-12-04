# -*- coding: utf-8 -*-
"""手工像素图标：每个像素都由代码精确控制，不依赖生图。

    python tools/make_pixel_icons.py

输出 32x32 的像素图，放大到 256 便于查看，同时生成多尺寸 .ico。
"""
import os
import struct
import sys
import zlib

# 四色调色板（和面板、和之前选中的图标一致）
BG = (243, 236, 220, 255)     # 米色底
NAVY = (26, 47, 78, 255)      # 深蓝描边
WHITE = (255, 255, 255, 255)  # 米饭、碗身
PALE = (168, 203, 232, 255)   # 浅蓝，鲸尾
SHADE = (214, 224, 234, 255)  # 极浅灰蓝，碗身暗部

PALETTE = {".": BG, "B": NAVY, "W": WHITE, "L": PALE, "S": SHADE}

N = 32  # 网格边长


def blank():
    return [["." for _ in range(N)] for _ in range(N)]


def hline(g, y, x0, x1, ch):
    if 0 <= y < N:
        for x in range(max(0, x0), min(N, x1 + 1)):
            g[y][x] = ch


def vline(g, x, y0, y1, ch):
    if 0 <= x < N:
        for y in range(max(0, y0), min(N, y1 + 1)):
            g[y][x] = ch


def rect(g, y0, y1, x0, x1, ch):
    for y in range(max(0, y0), min(N, y1 + 1)):
        for x in range(max(0, x0), min(N, x1 + 1)):
            g[y][x] = ch


def taper(g, y0, y1, half_top, half_bot, ch, cx=15.5):
    """上宽下窄的梯形，用来画碗身。"""
    for y in range(y0, y1 + 1):
        t = (y - y0) / max(1, (y1 - y0))
        half = half_top + (half_bot - half_top) * t
        for x in range(N):
            if abs(x - cx) <= half:
                g[y][x] = ch


def dome(g, y_base, half_w, height, ch):
    """半圆形饭堆：从 y_base 往上隆起 height 行。"""
    for i in range(height):
        y = y_base - i
        if y < 0:
            break
        # 椭圆：越往上越窄
        t = i / max(1, height - 1)
        half = half_w * (1 - t * t) ** 0.5
        for x in range(N):
            if abs(x - 15.5) <= half:
                g[y][x] = ch


def whale_tail(g, cx, y_top, h, ch="L", outline="B"):
    """两片独立的尾鳍 + 一根短柄。鳍横向伸展，比向上收拢更像鲸鱼尾。"""
    stem_h = max(2, h // 2)
    fin_h = h - stem_h
    # 柄
    for y in range(y_top + fin_h, y_top + h):
        for x in (cx, cx + 1):
            if 0 <= y < N:
                g[y][x] = ch
    # 两片尾鳍：越往上越向外，形成横向的「V」
    for i in range(fin_h):
        y = y_top + fin_h - 1 - i
        for x in range(cx - 2 - i, cx):
            if 0 <= x < N:
                g[y][x] = ch
        for x in range(cx + 2, cx + 4 + i):
            if 0 <= x < N:
                g[y][x] = ch
    add_outline(g, ch, outline)


def add_outline(g, fill_ch, outline_ch):
    """给指定颜色的色块描一圈边，让轮廓在浅色背景上站得住。"""
    marks = []
    for y in range(N):
        for x in range(N):
            if g[y][x] != fill_ch:
                continue
            for dy, dx in ((0, -1), (0, 1), (-1, 0), (1, 0)):
                ny, nx = y + dy, x + dx
                if 0 <= ny < N and 0 <= nx < N and g[ny][nx] == ".":
                    marks.append((ny, nx))
    for y, x in marks:
        g[y][x] = outline_ch


# ---------- 三个构图 ----------

def design_standard():
    """标准版：宽口碗，米饭冒尖，鲸尾短而清楚。"""
    g = blank()
    whale_tail(g, cx=15, y_top=2, h=6)
    dome(g, y_base=13, half_w=11, height=7, ch="W")
    rect(g, 14, 14, 4, 27, "B")
    taper(g, 15, 22, half_top=11.5, half_bot=7, ch="W")
    # 碗身左侧暗部，做出弧度
    for y in range(15, 23):
        t = (y - 15) / 7
        half = 11.5 + (7 - 11.5) * t
        left = max(0, int(15.5 - half))
        g[y][left] = "S"
        if left + 1 < N:
            g[y][left + 1] = "S"
    rect(g, 23, 24, 11, 20, "B")         # 圈足
    return g


def design_wide_bowl():
    """扁碗版：碗更宽更浅，像大口吃饭的碗。"""
    g = blank()
    whale_tail(g, cx=15, y_top=3, h=5)
    dome(g, y_base=14, half_w=12, height=6, ch="W")
    rect(g, 15, 15, 2, 29, "B")
    taper(g, 16, 22, half_top=13.5, half_bot=9, ch="W")
    for y in range(16, 23):
        t = (y - 16) / 6
        half = 13.5 + (9 - 13.5) * t
        left = max(0, int(15.5 - half))
        g[y][left] = "S"
        if left + 1 < N:
            g[y][left + 1] = "S"
    rect(g, 23, 24, 9, 22, "B")
    return g


def design_tall_rice():
    """高饭堆版：米饭冒得很高，尾巴最短，强调「冒尖」。"""
    g = blank()
    whale_tail(g, cx=15, y_top=2, h=4)
    dome(g, y_base=15, half_w=10, height=10, ch="W")
    rect(g, 16, 16, 5, 26, "B")
    taper(g, 17, 23, half_top=10.5, half_bot=6.5, ch="W")
    for y in range(17, 24):
        t = (y - 17) / 6
        half = 10.5 + (6.5 - 10.5) * t
        left = max(0, int(15.5 - half))
        g[y][left] = "S"
        if left + 1 < N:
            g[y][left + 1] = "S"
    rect(g, 24, 25, 11, 20, "B")
    return g


DESIGNS = [
    ("p1-标准", design_standard),
    ("p2-扁碗", design_wide_bowl),
    ("p3-高饭堆", design_tall_rice),
]


# ---------- 渲染与输出 ----------

class Img:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.buf = bytearray(w * h * 4)

    def put(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 4
            self.buf[i:i + 4] = bytes(color)

    def png(self):
        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data
                    + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
        ihdr = struct.pack(">IIBBBBB", self.w, self.h, 8, 6, 0, 0, 0)
        raw = b"".join(b"\x00" + bytes(self.buf[y * self.w * 4:(y + 1) * self.w * 4])
                       for y in range(self.h))
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def render(grid, scale):
    n = len(grid)
    img = Img(n * scale, n * scale)
    for y in range(n):
        for x in range(n):
            col = PALETTE[grid[y][x]]
            for dy in range(scale):
                for dx in range(scale):
                    img.put(x * scale + dx, y * scale + dy, col)
    return img


def write_ico(grid, out_path):
    """把 16/32/48/256 四个尺寸的 PNG 打包成 ICO。"""
    blobs = []
    for size in (16, 32, 48, 256):
        scale = size // N if size >= N else 1
        img = render(grid, scale) if size >= N else render(grid, 1)
        data = img.png()
        blobs.append((size, data))
    n = len(blobs)
    header = struct.pack("<HHH", 0, 1, n)
    offset = 6 + 16 * n
    entries, body = b"", b""
    for size, blob in blobs:
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32,
                               len(blob), offset)
        body += blob
        offset += len(blob)
    with open(out_path, "wb") as f:
        f.write(header + entries + body)


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(root, "icons-preview", "pixel")
    os.makedirs(out_dir, exist_ok=True)

    for name, fn in DESIGNS:
        grid = fn()
        big = render(grid, 8)          # 256x256，硬边放大
        path = os.path.join(out_dir, "%s.png" % name)
        with open(path, "wb") as f:
            f.write(big.png())
        # 同时存一份纯 32px 的，方便看真实像素密度
        small = render(grid, 1)
        with open(os.path.join(out_dir, "%s-32px.png" % name), "wb") as f:
            f.write(small.png())
        print("生成:", path)

    print("\n网格预览（终端里直接看结构）：")
    for name, fn in DESIGNS:
        print("\n--- %s ---" % name)
        for row in fn():
            print("".join(row).replace(".", " ").replace("B", "#").replace("W", "o").replace("L", "~").replace("S", "-"))


if __name__ == "__main__":
    main()
