# -*- coding: utf-8 -*-
"""生成候选图标（纯 Python 手写 PNG，不依赖 PIL）。

    python tools/make_icons.py

输出到 icons-preview/，每个设计一张 256px 的 PNG 便于挑选，
选定后再用 --ico 参数把某个设计打包成多尺寸 icon.ico。
"""
import os
import struct
import sys
import zlib

# 配色
BLUE = (47, 111, 179, 255)        # 主色，和面板一致
BLUE_DARK = (31, 78, 127, 255)
RICE = (250, 250, 245, 255)       # 米饭白
BOWL = (255, 255, 255, 255)
BOWL_SHADE = (222, 232, 242, 255)
ACCENT = (232, 163, 61, 255)      # 暖橙，点缀
ACCENT_DARK = (196, 128, 38, 255)
INK = (26, 42, 58, 255)


class Canvas:
    """极简画布，坐标用 0~1 的归一化值，便于按尺寸缩放。"""

    def __init__(self, size):
        self.size = size
        self.buf = bytearray(size * size * 4)

    def _blend(self, x, y, color):
        if x < 0 or y < 0 or x >= self.size or y >= self.size:
            return
        i = (y * self.size + x) * 4
        a = color[3] / 255.0
        if a >= 0.999:
            self.buf[i:i + 4] = bytes(color)
            return
        for k in range(3):
            self.buf[i + k] = int(self.buf[i + k] * (1 - a) + color[k] * a)
        self.buf[i + 3] = max(self.buf[i + 3], color[3])

    def rounded_rect(self, x0, y0, x1, y1, r, color):
        px0, py0 = int(x0 * self.size), int(y0 * self.size)
        px1, py1 = int(x1 * self.size), int(y1 * self.size)
        pr = int(r * self.size)
        for y in range(py0, py1):
            for x in range(px0, px1):
                # 四角做圆
                cx = min(max(x, px0 + pr), px1 - pr - 1)
                cy = min(max(y, py0 + pr), py1 - pr - 1)
                if (x - cx) ** 2 + (y - cy) ** 2 <= pr * pr:
                    self._blend(x, y, color)

    def circle(self, cx, cy, r, color):
        pcx, pcy, pr = cx * self.size, cy * self.size, r * self.size
        for y in range(int(pcy - pr) - 1, int(pcy + pr) + 2):
            for x in range(int(pcx - pr) - 1, int(pcx + pr) + 2):
                if (x - pcx) ** 2 + (y - pcy) ** 2 <= pr * pr:
                    self._blend(x, y, color)

    def ellipse(self, cx, cy, rx, ry, color):
        pcx, pcy = cx * self.size, cy * self.size
        prx, pry = rx * self.size, ry * self.size
        for y in range(int(pcy - pry) - 1, int(pcy + pry) + 2):
            for x in range(int(pcx - prx) - 1, int(pcx + prx) + 2):
                if ((x - pcx) / prx) ** 2 + ((y - pcy) / pry) ** 2 <= 1:
                    self._blend(x, y, color)

    def polygon(self, pts, color):
        p = [(x * self.size, y * self.size) for x, y in pts]
        ys = [q[1] for q in p]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(len(p)):
                x1, y1 = p[i]
                x2, y2 = p[(i + 1) % len(p)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                for x in range(int(xs[i]), int(xs[i + 1]) + 1):
                    self._blend(x, y, color)

    def arc_band(self, cx, cy, r_out, r_in, a0, a1, color):
        """环形扇区，角度用度数，0 度指向右，顺时针。"""
        import math
        pcx, pcy = cx * self.size, cy * self.size
        ro, ri = r_out * self.size, r_in * self.size
        for y in range(int(pcy - ro) - 1, int(pcy + ro) + 2):
            for x in range(int(pcx - ro) - 1, int(pcx + ro) + 2):
                dx, dy = x - pcx, y - pcy
                d = (dx * dx + dy * dy) ** 0.5
                if not (ri <= d <= ro):
                    continue
                ang = math.degrees(math.atan2(dy, dx)) % 360
                if a0 <= ang <= a1:
                    self._blend(x, y, color)

    def png(self):
        def chunk(tag, data):
            return (struct.pack(">I", len(data)) + tag + data
                    + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
        ihdr = struct.pack(">IIBBBBB", self.size, self.size, 8, 6, 0, 0, 0)
        raw = b"".join(b"\x00" + bytes(self.buf[y * self.size * 4:(y + 1) * self.size * 4])
                       for y in range(self.size))
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def downsample(canvas, factor):
    """超采样降噪：把大图按 factor 平均成小图，得到抗锯齿边缘。"""
    n = canvas.size // factor
    out = Canvas(n)
    for y in range(n):
        for x in range(n):
            r = g = b = a = 0
            for dy in range(factor):
                for dx in range(factor):
                    i = ((y * factor + dy) * canvas.size + (x * factor + dx)) * 4
                    r += canvas.buf[i]; g += canvas.buf[i + 1]
                    b += canvas.buf[i + 2]; a += canvas.buf[i + 3]
            m = factor * factor
            j = (y * n + x) * 4
            out.buf[j] = r // m; out.buf[j + 1] = g // m
            out.buf[j + 2] = b // m; out.buf[j + 3] = a // m
    return out


# ---------- 四个候选设计 ----------

def design_bowl_badge(c):
    """蓝底白碗：最直白的一碗饭。碗口宽扁，米饭高出碗沿才像饭。"""
    c.rounded_rect(0.02, 0.02, 0.98, 0.98, 0.22, BLUE)
    # 米饭堆：三个重叠的椭圆，中间高两边低
    c.ellipse(0.50, 0.47, 0.31, 0.15, RICE)
    c.ellipse(0.39, 0.43, 0.15, 0.12, RICE)
    c.ellipse(0.61, 0.43, 0.15, 0.12, RICE)
    c.ellipse(0.50, 0.39, 0.17, 0.13, RICE)
    # 碗身：上宽下窄
    c.polygon([(0.15, 0.55), (0.85, 0.55), (0.70, 0.84), (0.30, 0.84)], BOWL)
    # 碗底弧度
    c.ellipse(0.50, 0.84, 0.20, 0.05, BOWL)
    # 碗沿：压在米饭和碗身的交界处
    c.rounded_rect(0.13, 0.52, 0.87, 0.585, 0.032, BOWL)


def design_bowl_outline(c):
    """白底蓝碗：浅色风格。米饭和碗用同一色，靠碗沿的留白分隔。"""
    c.rounded_rect(0.02, 0.02, 0.98, 0.98, 0.22, (233, 240, 247, 255))
    c.rounded_rect(0.05, 0.05, 0.95, 0.95, 0.20, (255, 255, 255, 255))
    # 米饭
    c.ellipse(0.50, 0.47, 0.29, 0.14, BLUE)
    c.ellipse(0.40, 0.43, 0.14, 0.11, BLUE)
    c.ellipse(0.60, 0.43, 0.14, 0.11, BLUE)
    # 碗身
    c.polygon([(0.17, 0.56), (0.83, 0.56), (0.69, 0.83), (0.31, 0.83)], BLUE)
    c.ellipse(0.50, 0.83, 0.19, 0.048, BLUE_DARK)
    # 碗沿用背景色划一道，把米饭和碗身分开
    c.rounded_rect(0.15, 0.535, 0.85, 0.575, 0.02, (255, 255, 255, 255))


def design_chopsticks(c):
    """碗 + 筷子。筷子先画、米饭后画，下半截被米饭盖住，看着才像插进饭里。"""
    c.rounded_rect(0.02, 0.02, 0.98, 0.98, 0.22, BLUE)
    # 筷子：从右上斜插。两根底部略微收拢，才像「一双」，平行会像两根棍子
    for off in (0.0, 0.066):
        x0, y0 = 0.695 + off, 0.125
        x1, y1 = 0.425 + off * 0.55, 0.70
        c.polygon([(x0 - 0.0105, y0), (x0 + 0.0105, y0),
                   (x1 + 0.0105, y1), (x1 - 0.0105, y1)], ACCENT)
        # 筷头一小段深色，增加立体感
        c.polygon([(x0 - 0.0105, y0), (x0 + 0.0105, y0),
                   (x0 + 0.0105, y0 + 0.042), (x0 - 0.0105, y0 + 0.042)], ACCENT_DARK)
    # 米饭堆：三团叠出尖顶，盖住筷子下半截
    c.ellipse(0.465, 0.565, 0.315, 0.132, RICE)
    c.ellipse(0.355, 0.532, 0.143, 0.112, RICE)
    c.ellipse(0.575, 0.532, 0.143, 0.112, RICE)
    c.ellipse(0.465, 0.488, 0.165, 0.122, RICE)
    # 碗身
    c.polygon([(0.115, 0.625), (0.815, 0.625), (0.675, 0.862), (0.255, 0.862)], BOWL)
    c.ellipse(0.465, 0.862, 0.212, 0.05, BOWL)
    # 圈足
    c.polygon([(0.390, 0.882), (0.540, 0.882), (0.554, 0.922), (0.376, 0.922)], BOWL_SHADE)
    # 碗沿
    c.rounded_rect(0.093, 0.592, 0.837, 0.652, 0.03, BOWL)



def design_bowl_whale(c):
    """碗 + 鲸鱼尾：呼应「大肥鱼」梗，尾巴要粗壮才像鱼。"""
    c.rounded_rect(0.02, 0.02, 0.98, 0.98, 0.22, BLUE)
    # 鲸鱼尾：中间细、两片宽，像个心形分叉
    c.polygon([(0.50, 0.36), (0.44, 0.24),
               (0.26, 0.10), (0.36, 0.30), (0.50, 0.36)], RICE)
    c.polygon([(0.50, 0.36), (0.56, 0.24),
               (0.74, 0.10), (0.64, 0.30), (0.50, 0.36)], RICE)
    # 米饭
    c.ellipse(0.50, 0.52, 0.28, 0.13, RICE)
    c.ellipse(0.40, 0.49, 0.13, 0.10, RICE)
    c.ellipse(0.60, 0.49, 0.13, 0.10, RICE)
    # 碗身
    c.polygon([(0.15, 0.58), (0.83, 0.58), (0.69, 0.85), (0.29, 0.85)], BOWL)
    c.ellipse(0.50, 0.85, 0.20, 0.05, BOWL)
    c.ellipse(0.50, 0.855, 0.155, 0.032, BOWL_SHADE)
    c.rounded_rect(0.13, 0.55, 0.85, 0.615, 0.032, BOWL)


def design_minimal(c):
    """极简：只有碗和一道饭线，小尺寸下最清楚。"""
    c.rounded_rect(0.02, 0.02, 0.98, 0.98, 0.22, BLUE)
    # 碗（白色实心，上宽下窄）
    c.polygon([(0.16, 0.56), (0.84, 0.56), (0.70, 0.84), (0.30, 0.84)], BOWL)
    c.ellipse(0.50, 0.84, 0.20, 0.05, BOWL)
    # 碗沿加厚
    c.rounded_rect(0.14, 0.53, 0.86, 0.60, 0.035, BOWL)
    # 米饭：白色扁椭圆，压在深蓝碗沿上方，靠明度差区分
    c.ellipse(0.50, 0.49, 0.27, 0.105, RICE)
    c.rounded_rect(0.14, 0.555, 0.86, 0.605, 0.025, BLUE_DARK)


DESIGNS = [
    ("1-蓝底白碗", design_bowl_badge),
    ("2-白底蓝碗", design_bowl_outline),
    ("3-碗加筷子", design_chopsticks),
    ("4-碗加鲸鱼尾", design_bowl_whale),
    ("5-极简暖饭", design_minimal),
]


def render(fn, size, ss=4):
    big = Canvas(size * ss)
    fn(big)
    return downsample(big, ss)


def write_png(canvas, path):
    with open(path, "wb") as f:
        f.write(canvas.png())


def write_ico(designs_paths, out):
    """把多个尺寸的 PNG 打包成 ICO（Vista+ 支持内嵌 PNG）。"""
    blobs = []
    for p in designs_paths:
        with open(p, "rb") as f:
            blobs.append((p, f.read()))
    n = len(blobs)
    header = struct.pack("<HHH", 0, 1, n)
    offset = 6 + 16 * n
    entries, data = b"", b""
    for p, blob in blobs:
        size = 256 if "256" in p else int(os.path.basename(p).split("_")[-1].split(".")[0])
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(blob), offset)
        data += blob
        offset += len(blob)
    with open(out, "wb") as f:
        f.write(header + entries + data)


def main():
    out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons-preview")
    os.makedirs(out_dir, exist_ok=True)
    for name, fn in DESIGNS:
        c = render(fn, 256)
        path = os.path.join(out_dir, "%s.png" % name)
        write_png(c, path)
        print("生成:", path)
    print("\n挑好之后，把名字传给 --ico 参数生成 icon.ico，例如：")
    print("  python tools/make_icons.py --ico 1-蓝底白碗")


if __name__ == "__main__":
    main()
