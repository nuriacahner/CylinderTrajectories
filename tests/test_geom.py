"""Offline checks of ct_geom (no Fusion):  py -3.10 tests\\test_geom.py"""
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ct_geom as G  # noqa: E402

fails = []


def check(cond, msg):
    if not cond:
        fails.append(msg)
        print('FAIL', msg)


def box_mesh(lo, hi):
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    V = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    F = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
         (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return [c for v in V for c in v], [i for f in F for i in f]


def sphere_mesh(c, r, n=24):
    V, F = [], []
    for i in range(n + 1):
        th = math.pi * i / n
        for j in range(2 * n):
            ph = math.pi * j / n
            V.append((c[0] + r * math.sin(th) * math.cos(ph), c[1] + r * math.sin(th) * math.sin(ph),
                      c[2] + r * math.cos(th)))
    W = 2 * n
    for i in range(n):
        for j in range(W):
            a, b = i * W + j, i * W + (j + 1) % W
            cc, d = (i + 1) * W + j, (i + 1) * W + (j + 1) % W
            F += [(a, cc, b), (b, cc, d)]
    return [x for v in V for x in v], [k for f in F for k in f]


# 1. parity inside test
m = G.MeshInside(*box_mesh((0, 0, 0), (1, 2, 3)))
check(m.contains((0.5, 1, 1.5)), 'box centre inside')
check(not m.contains((1.5, 1, 1.5)), 'outside +x')
check(not m.contains((-0.5, 1, 1.5)), 'outside -x')
check(m.contains((0.5, 0.0, 0.0)) in (True, False), 'edge point does not crash')
s = G.MeshInside(*sphere_mesh((1, 2, 3), 1.0))
random.seed(1)
wrong = 0
for _ in range(2000):
    p = (1 + random.uniform(-1.3, 1.3), 2 + random.uniform(-1.3, 1.3), 3 + random.uniform(-1.3, 1.3))
    d = math.dist(p, (1, 2, 3))
    if abs(d - 1.0) < 0.02:
        continue
    if s.contains(p) != (d < 0.99):
        wrong += 1
check(wrong == 0, 'sphere: %d wrong of 2000' % wrong)

# 2. names
check(G.name_number('Cylinder 3 [part]') == 3, 'Cylinder 3 [part]')
check(G.name_number('Cylinder9 [part]') == 9, 'Cylinder9 [part]')
check(G.name_number('Cylinder 1 [part] [offset +0.20]') == 1, 'offset suffix ignored')
check(G.name_number('AK distal [part]') is None, 'AK no number')
check(G.guess_role('AK distal [part]', 1.92) == 'kwire', 'AK -> kwire')
check(G.guess_role('Cylinder 2 [part]', 2.4) == 'screw', '2.4 -> screw')
check(G.guess_role('Cylinder 2 [part]', 1.6) == 'kwire', 'thin -> kwire')
check(G.guess_role('Black', 2.4) == 'screw', 'no false AK match inside a word')

# 3. axis meets plane
c = G.axis_plane_point((0, 0, 0), (0, 0, 1), (5, 5, 2), (0, 0, -1))
check(c is not None and math.dist(c, (0, 0, 2)) < 1e-12, 'axis-plane point')

# 4. decide: distal box z in [0,10], proximal z in [-20,0); bone along -z = proximal
dist = G.MeshInside(*box_mesh((0, 0, 0), (10, 10, 10)))
prox = G.MeshInside(*box_mesh((0, 0, -20), (10, 10, -0.001)))
rows = [
    # screws enter from x<0 (head outside) into the distal box; drawn in mixed directions
    {'name': 'Cylinder 4 [part]', 'diam_mm': 2.4, 'p0': (-1, 5, 6), 'p1': (3, 5, 6)},
    {'name': 'Cylinder 2 [part]', 'diam_mm': 2.4, 'p0': (3, 5, 4), 'p1': (-1, 5, 4)},
    {'name': 'Cylinder 7 [part]', 'diam_mm': 2.4, 'p0': (-1, 5, -8), 'p1': (3, 5, -8)},
    {'name': 'Screw', 'diam_mm': 2.4, 'p0': (-1, 5, -12), 'p1': (3, 5, -12)},
    # k-wires right through (both ends outside), drawn against the screws' direction
    {'name': 'AK proximal-proximal [part]', 'diam_mm': 1.92, 'p0': (12, 5, -15), 'p1': (-2, 5, -15)},
    {'name': 'AK distal [part]', 'diam_mm': 1.92, 'p0': (12, 5, 8), 'p1': (-2, 5, 8)},
    {'name': 'AK proximal-distal [part]', 'diam_mm': 1.92, 'p0': (12, 5, -5), 'p1': (-2, 5, -5)},
]
G.decide(rows, dist.contains, prox.contains, (5, 5, 5), (5, 5, -10))
by = {r['name']: r for r in rows}
check([by[n]['id'] for n in ('AK distal [part]', 'AK proximal-distal [part]', 'AK proximal-proximal [part]')]
      == ['K1', 'K2', 'K3'], 'k-wires distal -> proximal: %s' % [r['id'] for r in rows])
check(by['Cylinder 4 [part]']['id'] == 'S4' and by['Cylinder 2 [part]']['id'] == 'S2'
      and by['Cylinder 7 [part]']['id'] == 'S7', 'screw ids from names')
check(by['Screw']['id'] == 'S1', 'unnumbered screw gets the first free number: %s' % by['Screw']['id'])
check([by[n]['fragment'] for n in ('Cylinder 4 [part]', 'Cylinder 2 [part]', 'AK distal [part]')]
      == ['distal'] * 3, 'distal fragments')
check([by[n]['fragment'] for n in ('Cylinder 7 [part]', 'Screw', 'AK proximal-distal [part]',
                                    'AK proximal-proximal [part]')] == ['proximal'] * 4, 'proximal fragments')
for r in rows:
    check(r['tip'][0] > r['head'][0], '%s points +x (head -> tip), how=%s' % (r['name'], r['dir_how']))
check(by['Cylinder 2 [part]']['dir_how'] == 'bone' and by['AK distal [part]']['dir_how'] == 'mean',
      'direction sources')
check(all(r['frag_sure'] for r in rows), 'all fragments sure')

# 5. a line crossing both fragments is flagged
r = [{'name': 'Cylinder 1', 'diam_mm': 2.4, 'p0': (5, 5, 5), 'p1': (5, 5, -6)}]
G.decide(r, dist.contains, prox.contains, (5, 5, 5), (5, 5, -10))
check(not r[0]['frag_sure'] and r[0]['notes'], 'crossing line flagged')

print('OK' if not fails else '%d FAILED' % len(fails))
sys.exit(1 if fails else 0)
