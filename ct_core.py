"""CylinderTrajectories - the working code. RE-IMPORTED on every command (hot reload).

Trajectories From Cylinders: the screw / k-wire cylinders of a plan become the lines of a
trajectory sketch, tagged so the Osteotomy Planner's Sync finds them. The same steps as
by hand:

  1. a new sketch (lines in 3D);
  2. Include the two base edges of every cylinder;
  3. a line from the centre of one base to the centre of the other, per cylinder;
  4. delete the included base curves (and their points), so only the lines are left;
  5. tag every line: traj_id, fragment, role (attribute group 'OsteotomyPlanner').

It writes the planner's tag format, but never imports or changes the planner.

Each cylinder is checked: one cylindrical face, two flat end faces. The centre of each base
is where the cylinder's axis meets that end's plane; the included curve's centre must agree
with it (it is used when it does, the report gives the largest difference).

Decided for each line (ct_geom.decide), shown in the dialog where it can be changed:
  fragment  which fragment body most of the line lies in;
  role      'AK' / k-wire in the name, else diameter < 2.2 mm -> kwire, else screw;
  direction head (outside the bone) -> tip (inside); k-wires (both ends outside) take the
            screws' mean direction;
  ID        k-wires K1.. distal -> proximal; screws S<n> from the number in the name.
Nothing may live in a module global between events: the dialog state is in
sys.modules['ct_state'].
"""

import json
import math
import os
import sys
import time
import traceback

import adsk.core
import adsk.fusion

ADDIN_DIR = os.path.dirname(os.path.realpath(__file__))
if ADDIN_DIR not in sys.path:
    sys.path.insert(0, ADDIN_DIR)
import importlib  # noqa: E402
import ct_geom  # noqa: E402
importlib.reload(ct_geom)
G = ct_geom

VERSION = '0.1.0'
LOG_PATH = os.path.join(ADDIN_DIR, 'CylinderTrajectories.log')
TAG_GROUP = 'OsteotomyPlanner'          # the planner's tag format (read by its Sync)
DEFAULT_SKETCH = 'Screw trajectories'
CENTRE_TOL_MM = 0.01
CM = 10.0
ROLES = [('screw', 'Screw'), ('kwire', 'K-wire')]
FRAGS = [('distal', 'Distal'), ('proximal', 'Proximal')]


def log(msg):
    try:
        with open(LOG_PATH, 'a', encoding='utf-8') as fh:
            fh.write('%s  %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), msg))
    except Exception:
        pass


class _State:
    rows = []          # analysed rows of the current dialog
    quiet = False      # tests: no message boxes (they block the bridge); last report kept
    last = None
    gen = 0            # suffix of the table's input ids (rebuilt tables need new ids)
    testers = {}       # token|count -> MeshInside / BRep tester


def state():
    m = sys.modules.get('ct_state')
    if m is None:
        import types
        m = types.ModuleType('ct_state')
        m.st = _State()
        sys.modules['ct_state'] = m
    return m.st


def _p(pt):
    return (pt.x, pt.y, pt.z)


# --------------------------------------------------------------------------- #
# cylinders
# --------------------------------------------------------------------------- #

def analyse_cylinder(body):
    """{'name', 'body', 'ok', 'why', 'diam_mm', 'p0', 'p1', 'ends': [(face, edges), ...]}"""
    r = {'name': body.name, 'body': body, 'ok': False, 'why': ''}
    cyl = [f for f in body.faces if f.geometry.surfaceType == adsk.core.SurfaceTypes.CylinderSurfaceType]
    flat = [f for f in body.faces if f.geometry.surfaceType == adsk.core.SurfaceTypes.PlaneSurfaceType]
    if len(cyl) != 1 or len(flat) != 2 or body.faces.count != 3:
        r['why'] = 'not a plain cylinder (%d round, %d flat, %d faces)' % (len(cyl), len(flat), body.faces.count)
        return r
    g = adsk.core.Cylinder.cast(cyl[0].geometry)
    o, ax = _p(g.origin), G.unit(_p(g.axis))
    ends = []
    for f in flat:
        pl = adsk.core.Plane.cast(f.geometry)
        c = G.axis_plane_point(o, ax, _p(pl.origin), _p(pl.normal))
        if c is None:
            r['why'] = 'an end face is parallel to the axis'
            return r
        ends.append((c, f))
    r['diam_mm'] = g.radius * 2 * CM
    r['p0'], r['p1'] = ends[0][0], ends[1][0]
    r['faces'] = [ends[0][1], ends[1][1]]
    if G.norm(G.sub(r['p1'], r['p0'])) * CM < 0.1:
        r['why'] = 'shorter than 0.1 mm'
        return r
    r['ok'] = True
    return r


# --------------------------------------------------------------------------- #
# fragments: point-inside testers
# --------------------------------------------------------------------------- #

def mesh_triangles(mb):
    """(coords, triangle indices) of a mesh body; quads split in two. MeshBody.mesh is a
    PolygonMesh: triangles and quads come in separate lists (other polygons are rare in
    imported STL/OBJ and are fanned)."""
    m = mb.mesh
    # an empty list raises (InternalValidationError: return_size > 0): check the counts
    tri = list(m.triangleNodeIndices) if m.triangleCount else []
    q = list(m.quadNodeIndices) if m.quadCount else []
    for i in range(0, len(q), 4):
        a, b, c, d = q[i:i + 4]
        tri += [a, b, c, a, c, d]
    if m.polygonCount:
        poly = list(m.polygonNodeIndices)
        k = 0
        for n in list(m.nodeCountPerPolygon):
            v = poly[k:k + n]
            for j in range(1, n - 1):
                tri += [v[0], v[j], v[j + 1]]
            k += n
    return list(m.nodeCoordinatesAsDouble), tri


def _tester(body):
    st = state()
    mb = adsk.fusion.MeshBody.cast(body)
    if mb:
        m = mb.mesh
        key = '%s|%d' % (body.entityToken, m.nodeCount)
        t = st.testers.get(key)
        if t is None:
            t = G.MeshInside(*mesh_triangles(mb))
            st.testers = {k: v for k, v in st.testers.items() if not k.startswith(body.entityToken)}
            st.testers[key] = t
        return t.contains
    bb = adsk.fusion.BRepBody.cast(body)

    def inside(p):
        return bb.pointContainment(adsk.core.Point3D.create(*p)) == \
            adsk.fusion.PointContainment.PointInsidePointContainment
    return inside


def _center(body):
    b = body.boundingBox
    return ((b.minPoint.x + b.maxPoint.x) / 2, (b.minPoint.y + b.maxPoint.y) / 2,
            (b.minPoint.z + b.maxPoint.z) / 2)


def analyse(cyl_bodies, distal, proximal):
    """Rows for the dialog: every picked body, decided where it is a cylinder."""
    rows = [analyse_cylinder(b) for b in cyl_bodies]
    good = [r for r in rows if r['ok']]
    if good and distal and proximal:
        G.decide(good, _tester(distal), _tester(proximal), _center(distal), _center(proximal))
    return rows


# --------------------------------------------------------------------------- #
# existing tags
# --------------------------------------------------------------------------- #

def tagged_lines(des):
    """{traj_id: [sketch name, ...]} of tagged lines that still exist (a tag whose line is
    gone has no parent and is skipped, like the planner does)."""
    out = {}
    for a in des.findAttributes(TAG_GROUP, 'traj_id'):
        ln = adsk.fusion.SketchLine.cast(a.parent)
        if ln is None or not ln.isValid:
            continue
        out.setdefault(a.value, []).append(ln.parentSketch.name)
    return out


# --------------------------------------------------------------------------- #
# build
# --------------------------------------------------------------------------- #

def _unique_sketch_name(des, name):
    names = set(s.name for c in des.allComponents for s in c.sketches)
    if name not in names:
        return name
    k = 2
    while '%s (%d)' % (name, k) in names:
        k += 1
    return '%s (%d)' % (name, k)


def _included_centre(sk, ents):
    """World centre of the circle / ellipse / arc among included entities, or None."""
    for i in range(ents.count):
        e = ents.item(i)
        for cast in (adsk.fusion.SketchCircle, adsk.fusion.SketchEllipse, adsk.fusion.SketchArc):
            c = cast.cast(e)
            if c:
                return _p(sk.sketchToModelSpace(c.centerSketchPoint.geometry))
    return None


def build(des, rows, sketch_name):
    """rows: decided rows with final 'id', 'role', 'fragment', 'head', 'tip'.
    Returns a report dict."""
    root = des.rootComponent
    sk = root.sketches.add(root.xYConstructionPlane)
    sk.name = _unique_sketch_name(des, sketch_name)
    rep = {'sketch': sk.name, 'lines': [], 'max_centre_diff_mm': 0.0, 'axis_used': []}
    try:
        # NOT isComputeDeferred: with it the included curves' centres were never found
        # (every line fell back to the axis centre)
        # 2. include both base edges of every cylinder
        centres = []
        for r in rows:
            got = []
            for face in r['faces']:
                for i in range(face.edges.count):
                    e = sk.include(face.edges.item(i))
                    c = _included_centre(sk, e)
                    if c is not None:
                        got.append(c)
                        break
                else:
                    got.append(None)
            centres.append(got)
        # 3. a line from centre to centre (head -> tip), at the included centres
        lines = []
        for r, got in zip(rows, centres):
            ends = []
            for want in (r['head'], r['tip']):
                cand = [c for c in got if c is not None]
                best = min(cand, key=lambda c: G.norm(G.sub(c, want))) if cand else None
                d = G.norm(G.sub(best, want)) * CM if best else None
                if best is None or d > CENTRE_TOL_MM:
                    ends.append(want)                    # the axis centre
                    rep['axis_used'].append(r['id'])
                else:
                    ends.append(best)
                    rep['max_centre_diff_mm'] = max(rep['max_centre_diff_mm'], d)
            a = sk.modelToSketchSpace(adsk.core.Point3D.create(*ends[0]))
            b = sk.modelToSketchSpace(adsk.core.Point3D.create(*ends[1]))
            ln = sk.sketchCurves.sketchLines.addByTwoPoints(a, b)
            lines.append(ln)
        # 4. delete everything else the include brought in (curves, then loose points)
        keep_curves = set(l.entityToken for l in lines)
        keep_pts = set()
        for l in lines:
            keep_pts.add(l.startSketchPoint.entityToken)
            keep_pts.add(l.endSketchPoint.entityToken)
        for c in [sk.sketchCurves.item(i) for i in range(sk.sketchCurves.count)]:
            if c.isValid and c.entityToken not in keep_curves:
                c.deleteMe()
        origin = sk.originPoint.entityToken
        for p in [sk.sketchPoints.item(i) for i in range(sk.sketchPoints.count)]:
            if p.isValid and p.entityToken not in keep_pts and p.entityToken != origin:
                p.deleteMe()
        # 5. tags
        for r, ln in zip(rows, lines):
            ln.attributes.add(TAG_GROUP, 'traj_id', r['id'])
            ln.attributes.add(TAG_GROUP, 'fragment', r['fragment'])
            ln.attributes.add(TAG_GROUP, 'role', r['role'])
            g = ln.worldGeometry
            rep['lines'].append({'id': r['id'], 'body': r['name'], 'fragment': r['fragment'],
                                 'role': r['role'], 'len_mm': round(g.startPoint.distanceTo(g.endPoint) * CM, 2)})
        rep['curves_left'] = sk.sketchCurves.count
        rep['points_left'] = sk.sketchPoints.count
    except Exception:
        try:
            sk.deleteMe()          # no half-built sketch left behind
        except Exception:
            pass
        raise
    return rep


# --------------------------------------------------------------------------- #
# dialog
# --------------------------------------------------------------------------- #

def _sel_bodies(inputs, iid):
    s = inputs.itemById(iid)
    return [s.selection(i).entity for i in range(s.selectionCount)]


def _one(inputs, iid):
    b = _sel_bodies(inputs, iid)
    return b[0] if b else None


def _stored_fragments(des):
    """The fragments the Osteotomy Planner stored (read only): (distal final, proximal)."""
    a = des.attributes.itemByName(TAG_GROUP, 'bodies')
    if not a:
        return None, None
    try:
        d = json.loads(a.value)
    except Exception:
        return None, None

    def ent(tok):
        e = des.findEntityByToken(tok) if tok else []
        return e[0] if e else None
    return ent(d.get('distal_final')), ent(d.get('proximal'))


def on_created(app, cmd):
    des = adsk.fusion.Design.cast(app.activeProduct)
    st = state()
    st.rows = []
    cmd.okButtonText = 'Create lines'
    cmd.setDialogMinimumSize(560, 420)
    inputs = cmd.commandInputs
    s = inputs.addSelectionInput('cyl', 'Cylinders', 'The screw and k-wire cylinder bodies (solid).')
    s.addSelectionFilter('SolidBodies')
    s.setSelectionLimits(0, 0)
    for iid, label, tip in (('distal', 'Distal fragment', 'The distal fragment where the lines are '
                             '(final position). Solid or mesh body.'),
                            ('proximal', 'Proximal fragment', 'The proximal fragment. Solid or mesh body.')):
        f = inputs.addSelectionInput(iid, label, tip)
        f.addSelectionFilter('SolidBodies')
        f.addSelectionFilter('MeshBodies')
        f.setSelectionLimits(0, 1)
    inputs.addStringValueInput('name', 'Sketch name', DEFAULT_SKETCH)
    t = inputs.addTableCommandInput('table', 'Lines', 5, '4:1:2:2:4')
    t.maximumVisibleRows = 14
    t.minimumVisibleRows = 4
    inputs.addTextBoxCommandInput('report', '', '', 4, True)
    # fragments stored by the planner; cylinder bodies selected before the command
    dist, prox = _stored_fragments(des) if des else (None, None)
    for iid, b in (('distal', dist), ('proximal', prox)):
        if b is not None:
            try:
                inputs.itemById(iid).addSelection(b)
            except Exception:
                pass
    sels = app.userInterface.activeSelections
    for i in range(sels.count):
        b = adsk.fusion.BRepBody.cast(sels.item(i).entity)
        if b and b.faces.count == 3:
            try:
                s.addSelection(b)
            except Exception:
                pass
    s.hasFocus = True
    _refresh(inputs)


def _text(table, iid, txt, row, col, tip=''):
    tb = table.commandInputs.addTextBoxCommandInput(iid, '', txt, 1, True)
    if tip:
        tb.tooltip = tip
    table.addCommandInput(tb, row, col)
    return tb


def _drop(table, iid, items, cur, row, col):
    dd = table.commandInputs.addDropDownCommandInput(iid, '', adsk.core.DropDownStyles.TextListDropDownStyle)
    for key, label in items:
        dd.listItems.add(label, key == cur)
    table.addCommandInput(dd, row, col)
    return dd


def _refresh(inputs):
    st = state()
    cyl = _sel_bodies(inputs, 'cyl')
    dist, prox = _one(inputs, 'distal'), _one(inputs, 'proximal')
    t0 = time.time()
    st.rows = analyse(cyl, dist, prox) if cyl else []
    table = adsk.core.TableCommandInput.cast(inputs.itemById('table'))
    table.clear()
    st.gen += 1
    g = st.gen
    for c, h in enumerate(('<b>Body</b>', '<b>ID</b>', '<b>Role</b>', '<b>Fragment</b>', '<b>Note</b>')):
        _text(table, 'h%d_%d' % (c, g), h, 0, c)
    ready = dist is not None and prox is not None
    for i, r in enumerate(st.rows):
        row = i + 1
        _text(table, 'n%d_%d' % (i, g), r['name'], row, 0)
        if not r['ok']:
            _text(table, 'x%d_%d' % (i, g), 'skipped: ' + r['why'], row, 4)
            continue
        if not ready:
            _text(table, 'x%d_%d' % (i, g), '%.2f mm, %.1f long' % (
                r['diam_mm'], G.norm(G.sub(r['p1'], r['p0'])) * CM), row, 4)
            continue
        idin = table.commandInputs.addStringValueInput('id%d_%d' % (i, g), '', r['id'])
        table.addCommandInput(idin, row, 1)
        _drop(table, 'ro%d_%d' % (i, g), ROLES, r['role'], row, 2)
        _drop(table, 'fr%d_%d' % (i, g), FRAGS, r['fragment'], row, 3)
        d, q = r['frag_counts']
        note = '%.2f mm · %.1f mm long' % (r['diam_mm'], G.norm(G.sub(r['p1'], r['p0'])) * CM)
        if r['notes']:
            note = 'CHECK: ' + ', '.join(r['notes']) + ' · ' + note
        _text(table, 'x%d_%d' % (i, g), note, row, 4,
              'Samples in distal / proximal: %d / %d of %d. Direction from: %s.'
              % (d, q, G.N_SAMPLES, r['dir_how']))
    msg = []
    if not cyl:
        msg.append('Pick the cylinder bodies (screws and k-wires).')
    if not ready:
        msg.append('Pick the distal and the proximal fragment (final position): they decide '
                   'each line\'s fragment, its direction and the k-wire order.')
    if cyl and ready:
        n = sum(1 for r in st.rows if r['ok'])
        msg.append('%d line(s) will be drawn, head (outside the bone) → tip, and tagged. '
                   'Change an ID, role or fragment in the table if needed.' % n)
        if time.time() - t0 > 1.0:
            msg.append('(analysed in %.1f s)' % (time.time() - t0))
    inputs.itemById('report').formattedText = '<br>'.join(msg)


def _final_rows(inputs):
    """Rows to build, with the table's ID / role / fragment."""
    st = state()
    g = st.gen
    out = []
    for i, r in enumerate(st.rows):
        if not r['ok'] or 'id' not in r:
            continue
        rr = dict(r)
        rr['id'] = inputs.itemById('id%d_%d' % (i, g)).value.strip()
        rr['role'] = ROLES[inputs.itemById('ro%d_%d' % (i, g)).selectedItem.index][0]
        rr['fragment'] = FRAGS[inputs.itemById('fr%d_%d' % (i, g)).selectedItem.index][0]
        out.append(rr)       # head / tip stay as decided
    return out


def _problems(des, rows):
    ids = [r['id'] for r in rows]
    p = []
    if any(not i for i in ids):
        p.append('Every line needs an ID.')
    dup = sorted(set(i for i in ids if ids.count(i) > 1))
    if dup:
        p.append('IDs used twice: %s.' % ', '.join(dup))
    have = tagged_lines(des)
    taken = ['%s (in «%s»)' % (i, ', '.join(have[i])) for i in ids if i in have]
    if taken:
        p.append('These IDs are already on lines of this design: %s. Untag those lines (Osteotomy '
                 'Planner, Screws tab) or delete their sketch first: two lines with one ID '
                 'confuse the planner\'s Sync.' % '; '.join(taken))
    return p


def on_input_changed(app, inputs, iid):
    if iid in ('cyl', 'distal', 'proximal'):
        _refresh(inputs)


def on_validate(inputs):
    st = state()
    return (any(r['ok'] and 'id' in r for r in st.rows)
            and _one(inputs, 'distal') is not None and _one(inputs, 'proximal') is not None)


def on_execute(app, cmd):
    inputs = cmd.commandInputs
    des = adsk.fusion.Design.cast(app.activeProduct)
    rows = _final_rows(inputs)
    probs = _problems(des, rows)
    st = state()
    if probs:
        st.last = {'problems': probs}
        if not st.quiet:
            app.userInterface.messageBox('\n\n'.join(probs), 'Trajectories From Cylinders')
        cmd.executeFailed = True
        cmd.executeFailedMessage = probs[0]
        return
    rep = build(des, rows, inputs.itemById('name').value.strip() or DEFAULT_SKETCH)
    log('built %s' % json.dumps(rep))
    st.last = rep
    if st.quiet:
        return
    lines = ['%s  %s  %s  %.2f mm  (%s)' % (l['id'], l['role'], l['fragment'], l['len_mm'], l['body'])
             for l in sorted(rep['lines'], key=lambda l: (l['id'][0], int(l['id'][1:]) if l['id'][1:].isdigit() else 0))]
    extra = ''
    if rep['axis_used']:
        extra = '\n\nAxis centre used (the included curve gave no centre within %.2f mm): %s' % (
            CENTRE_TOL_MM, ', '.join(sorted(set(rep['axis_used']))))
    app.userInterface.messageBox('Sketch «%s»: %d tagged line(s).\n\n%s%s' % (
        rep['sketch'], len(rep['lines']), '\n'.join(lines), extra), 'Trajectories From Cylinders')


# --------------------------------------------------------------------------- #
# dev bridge (tests in throwaway documents)
# --------------------------------------------------------------------------- #

def dev_run(des, cyl_bodies, distal, proximal, sketch_name=DEFAULT_SKETCH):
    """What OK does, without the dialog."""
    rows = [r for r in analyse(cyl_bodies, distal, proximal) if r['ok']]
    probs = _problems(des, rows)
    if probs:
        raise RuntimeError(' '.join(probs))
    return rows, build(des, rows, sketch_name)
