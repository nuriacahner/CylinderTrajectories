"""CylinderTrajectories - pure geometry (no adsk), so it can be tested offline.

Units: whatever the caller uses (Fusion: cm). Points are 3-tuples.
"""

import math
import re

# --------------------------------------------------------------------------- #
# vectors
# --------------------------------------------------------------------------- #


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm(a):
    return math.sqrt(dot(a, a))


def unit(a):
    n = norm(a)
    return mul(a, 1.0 / n) if n > 0 else (0.0, 0.0, 0.0)


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)


def axis_plane_point(axis_origin, axis_dir, plane_origin, plane_normal):
    """Where the cylinder's axis meets an end face's plane (the centre of that base)."""
    den = dot(axis_dir, plane_normal)
    if abs(den) < 1e-12:
        return None
    t = dot(sub(plane_origin, axis_origin), plane_normal) / den
    return add(axis_origin, mul(axis_dir, t))


# --------------------------------------------------------------------------- #
# point inside a closed triangle mesh: ray parity along +x, triangles bucketed in (y, z)
# --------------------------------------------------------------------------- #

class MeshInside:
    """Odd number of crossings of a ray along +x = inside. Needs a closed mesh."""

    JY, JZ = 1.234567e-7, 2.345678e-7          # nudge off edges and vertices

    def __init__(self, coords, indices, cell=None):
        n = len(coords) // 3
        self.P = [(coords[3 * i], coords[3 * i + 1], coords[3 * i + 2]) for i in range(n)]
        self.T = [(indices[3 * i], indices[3 * i + 1], indices[3 * i + 2])
                  for i in range(len(indices) // 3)]
        ys = [p[1] for p in self.P]
        zs = [p[2] for p in self.P]
        self.lo = (min(p[0] for p in self.P), min(ys), min(zs))
        self.hi = (max(p[0] for p in self.P), max(ys), max(zs))
        if cell is None:
            # about 4 triangles' width per cell
            span = max(self.hi[1] - self.lo[1], self.hi[2] - self.lo[2], 1e-9)
            cell = max(span / max(8.0, math.sqrt(len(self.T)) / 2.0), 1e-6)
        self.h = cell
        self.grid = {}
        for k, (a, b, c) in enumerate(self.T):
            pa, pb, pc = self.P[a], self.P[b], self.P[c]
            y0 = int(math.floor((min(pa[1], pb[1], pc[1]) - self.lo[1]) / cell))
            y1 = int(math.floor((max(pa[1], pb[1], pc[1]) - self.lo[1]) / cell))
            z0 = int(math.floor((min(pa[2], pb[2], pc[2]) - self.lo[2]) / cell))
            z1 = int(math.floor((max(pa[2], pb[2], pc[2]) - self.lo[2]) / cell))
            for iy in range(y0, y1 + 1):
                for iz in range(z0, z1 + 1):
                    self.grid.setdefault((iy, iz), []).append(k)

    def contains(self, p):
        x, y, z = p[0], p[1] + self.JY, p[2] + self.JZ
        if not (self.lo[0] <= x <= self.hi[0] and self.lo[1] <= y <= self.hi[1]
                and self.lo[2] <= z <= self.hi[2]):
            return False
        key = (int(math.floor((y - self.lo[1]) / self.h)), int(math.floor((z - self.lo[2]) / self.h)))
        n = 0
        for k in self.grid.get(key, ()):
            a, b, c = self.T[k]
            pa, pb, pc = self.P[a], self.P[b], self.P[c]
            # barycentric in the (y, z) projection
            d = (pb[1] - pa[1]) * (pc[2] - pa[2]) - (pc[1] - pa[1]) * (pb[2] - pa[2])
            if abs(d) < 1e-18:
                continue
            u = ((pb[1] - y) * (pc[2] - z) - (pc[1] - y) * (pb[2] - z)) / d
            v = ((pc[1] - y) * (pa[2] - z) - (pa[1] - y) * (pc[2] - z)) / d
            w = 1.0 - u - v
            if u < 0 or v < 0 or w < 0:
                continue
            if u * pa[0] + v * pb[0] + w * pc[0] > x:
                n += 1
        return n % 2 == 1


# --------------------------------------------------------------------------- #
# deciding fragment, role, direction and ID
# --------------------------------------------------------------------------- #

KWIRE_NAME = re.compile(r'(^|[^a-z])(ak|k[- ]?wire|kirschner|aguja)([^a-z]|$)', re.I)
KWIRE_MAX_DIAM_MM = 2.2
N_SAMPLES = 21


def guess_role(name, diam_mm):
    if KWIRE_NAME.search(name or ''):
        return 'kwire'
    return 'kwire' if diam_mm < KWIRE_MAX_DIAM_MM else 'screw'


def name_number(name):
    """'Cylinder 3 [part]' -> 3, 'Cylinder9 [part]' -> 9; None without a number. Text in
    brackets is ignored (Fusion's copy suffixes, '[part]', '[offset +0.20]')."""
    base = re.sub(r'\[[^\]]*\]|\([^)]*\)', ' ', name or '')
    nums = re.findall(r'\d+', base)
    return int(nums[-1]) if nums else None


def fragment_counts(p0, p1, in_distal, in_proximal, n=N_SAMPLES):
    """How many of n points inside the segment lie in each fragment."""
    d = q = 0
    for i in range(n):
        p = lerp(p0, p1, (i + 0.5) / n)
        d += 1 if in_distal(p) else 0
        q += 1 if in_proximal(p) else 0
    return d, q


def decide(rows, in_distal, in_proximal, distal_center, proximal_center):
    """rows: [{'name', 'diam_mm', 'p0', 'p1'}] -> each row gains
        'fragment' ('distal' / 'proximal'), 'frag_counts', 'frag_sure',
        'role', 'head', 'tip', 'dir_how', 'id', and a 'notes' list.
    Direction: head = the end outside its fragment, tip = the end inside it. A line with
    both ends outside (a k-wire through the bone) or both inside gets the mean direction
    of the decided ones. K-wires are numbered distal -> proximal, screws by the number in
    their name."""
    dp = unit(sub(proximal_center, distal_center))
    for r in rows:
        r['notes'] = []
        d, q = fragment_counts(r['p0'], r['p1'], in_distal, in_proximal)
        r['frag_counts'] = (d, q)
        if d > q:
            r['fragment'] = 'distal'
        elif q > d:
            r['fragment'] = 'proximal'
        else:
            mid = lerp(r['p0'], r['p1'], 0.5)
            r['fragment'] = ('distal' if norm(sub(mid, distal_center)) <= norm(sub(mid, proximal_center))
                             else 'proximal')
        r['frag_sure'] = (d > 0) != (q > 0)
        if not r['frag_sure']:
            r['notes'].append('in both fragments' if d and q else 'in neither fragment')
        r['role'] = guess_role(r['name'], r['diam_mm'])
        inside = in_distal if r['fragment'] == 'distal' else in_proximal
        i0, i1 = inside(r['p0']), inside(r['p1'])
        if i0 != i1:
            r['head'], r['tip'] = (r['p1'], r['p0']) if i0 else (r['p0'], r['p1'])
            r['dir_how'] = 'bone'
        else:
            r['head'], r['tip'] = r['p0'], r['p1']
            r['dir_how'] = None
    decided = [unit(sub(r['tip'], r['head'])) for r in rows if r['dir_how'] == 'bone']
    mean = None
    if decided:
        acc = (0.0, 0.0, 0.0)
        for v in decided:
            acc = add(acc, v)
        mean = unit(acc)
    for r in rows:
        if r['dir_how'] is None:
            if mean is not None:
                if dot(sub(r['tip'], r['head']), mean) < 0:
                    r['head'], r['tip'] = r['tip'], r['head']
                r['dir_how'] = 'mean'
            else:
                r['dir_how'] = 'as drawn'
    assign_ids(rows, dp)
    return rows


def assign_ids(rows, dp):
    """K-wires K1.. distal -> proximal along dp; screws S<n> from the name's number, the
    rest (no number / taken) numbered on, distal -> proximal."""
    def along(r):
        return dot(lerp(r['p0'], r['p1'], 0.5), dp)

    kw = sorted([r for r in rows if r['role'] == 'kwire'], key=along)
    for i, r in enumerate(kw):
        r['id'] = 'K%d' % (i + 1)
    used = set()
    rest = []
    for r in sorted([r for r in rows if r['role'] != 'kwire'], key=along):
        n = name_number(r['name'])
        if n is not None and n > 0 and n not in used:
            r['id'] = 'S%d' % n
            used.add(n)
        else:
            rest.append(r)
    k = 1
    for r in rest:
        while k in used:
            k += 1
        r['id'] = 'S%d' % k
        used.add(k)
        r['notes'].append('no number in its name' if name_number(r['name']) is None else 'number taken')
