"""Draw the toolbar icons (a cylinder seen at an angle, its axis line in orange). Pure Python PNG.

    py -3.10 tools/make_icons.py
"""

import math
import os
import struct
import zlib

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   'resources', 'CylinderTrajectories')
INK = (60, 60, 60)
ORANGE = (255, 120, 0)


def png(path, size, px):
    raw = b''.join(b'\x00' + bytes(c for p in row for c in p) for row in px)

    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data
                + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))

    with open(path, 'wb') as fh:
        fh.write(b'\x89PNG\r\n\x1a\n')
        fh.write(chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0)))
        fh.write(chunk(b'IDAT', zlib.compress(raw, 9)))
        fh.write(chunk(b'IEND', b''))


def _seg_dist(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / (vx * vx + vy * vy)))
    return math.hypot(px - ax - t * vx, py - ay - t * vy)


def _ellipse_dist(px, py, cx, cy, a, b, ang):
    # distance to an ellipse outline, approximately (sampled)
    best = 1e9
    ca, sa = math.cos(ang), math.sin(ang)
    for k in range(96):
        t = 2 * math.pi * k / 96
        x, y = a * math.cos(t), b * math.sin(t)
        ex, ey = cx + x * ca - y * sa, cy + x * sa + y * ca
        best = min(best, math.hypot(px - ex, py - ey))
    return best


def draw(size):
    ss = 4
    n = size * ss
    w = max(1.2, n / 16.0)
    # cylinder from lower-left to upper-right; ends are ellipses across the axis
    c0 = (0.30 * n, 0.70 * n)
    c1 = (0.70 * n, 0.30 * n)
    ang = math.atan2(c1[1] - c0[1], c1[0] - c0[0]) + math.pi / 2
    a, b = 0.17 * n, 0.07 * n
    ux, uy = math.cos(ang) * a, math.sin(ang) * a
    sides = [((c0[0] + ux, c0[1] + uy), (c1[0] + ux, c1[1] + uy)),
             ((c0[0] - ux, c0[1] - uy), (c1[0] - ux, c1[1] - uy))]
    ext = 0.14 * n
    d = (c1[0] - c0[0], c1[1] - c0[1])
    dl = math.hypot(*d)
    e0 = (c0[0] - d[0] / dl * ext, c0[1] - d[1] / dl * ext)
    e1 = (c1[0] + d[0] / dl * ext, c1[1] + d[1] / dl * ext)
    rows = []
    cov = [[None] * n for _ in range(n)]
    for y in range(n):
        for x in range(n):
            fx, fy = x + 0.5, y + 0.5
            for (pa, pb) in sides:
                if _seg_dist(fx, fy, pa[0], pa[1], pb[0], pb[1]) < w / 2.6:
                    cov[y][x] = INK
            if cov[y][x] is None:
                for cc in (c0, c1):
                    if abs(fx - cc[0]) < a + w and abs(fy - cc[1]) < a + w:
                        if _ellipse_dist(fx, fy, cc[0], cc[1], a, b, ang) < w / 2.6:
                            cov[y][x] = INK
            if _seg_dist(fx, fy, e0[0], e0[1], e1[0], e1[1]) < w / 1.5:
                cov[y][x] = ORANGE
    for y in range(size):
        row = []
        for x in range(size):
            acc = [0, 0, 0, 0]
            for sy in range(ss):
                for sx in range(ss):
                    c = cov[y * ss + sy][x * ss + sx]
                    if c:
                        acc[0] += c[0]
                        acc[1] += c[1]
                        acc[2] += c[2]
                        acc[3] += 1
            k = acc[3]
            row.append((acc[0] // k, acc[1] // k, acc[2] // k, 255 * k // (ss * ss)) if k else (0, 0, 0, 0))
        rows.append(row)
    return rows


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    for s in (16, 32, 64):
        png(os.path.join(OUT, '%dx%d.png' % (s, s)), s, draw(s))
    print('icons written to', OUT)
