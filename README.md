# Trajectories From Cylinders (CylinderTrajectories)

A Fusion 360 add-in that turns the **screw and K-wire cylinders** of a surgical plan into a
**trajectory sketch**: one line per cylinder, from the centre of one base to the centre of
the other, drawn head → tip and **tagged** with an ID, a role and a bone fragment.

The tags use the format of the *Osteotomy Planner* add-in (attribute group
`OsteotomyPlanner`: `traj_id`, `fragment`, `role`), so its Sync picks the lines up as if
they had been tagged by hand. The planner is not needed to run this add-in, and it is not
imported or changed.

## Why

Planned screws and K-wires often arrive as solid cylinders, e.g. converted from the meshes
of a planning program. Turning them into trajectory lines by hand means, for every cylinder:
1. A 3D sketch;
2. Include the two base circles;
3. A line from one centre to the other;
4. Delete the circles;
5. Tag the line: ID, screw or K-wire, which fragment.

With a dozen cylinders that is slow, and the IDs end up depending on the order the lines
were picked. This add-in does all of it in one step, with IDs that follow fixed rules.

## Using it

**PSI tab → Implant panel → Trajectories From Cylinders**

The button is in the **PSI** toolbar tab of the Design workspace, not in the Solid tab. The
add-in creates the PSI tab if it isn't there yet, and shares it with the other add-ins of
the suite. Only if the tab can't be created does the button go to **Solid → Create**
instead.

1. Open it. Cylinder bodies selected beforehand are picked up.
2. Pick:
   - **Cylinders:** the screw and K-wire cylinder bodies (solid bodies);
   - **Distal fragment** and **Proximal fragment:** the two bone fragments in their final
     position, solid or mesh. If the Osteotomy Planner's Case tab was run, they are filled
     in from what it stored.
3. Check the **table**: one row per cylinder with its **ID**, **Role** and **Fragment**,
   which you can change, and a note with its diameter and length. A row marked **CHECK**
   lies in both fragments or in neither.
4. Optionally change the **Sketch name** (default *Screw trajectories*).
5. Press **Create lines**.

The order you pick the cylinders in doesn't matter.

| Decided | Rule |
|---|---|
| **Fragment** | the fragment most of the line lies in (21 points along it) |
| **Role** | "AK", "K-wire", "Kirschner" or "aguja" in the name, else diameter < 2.2 mm → K-wire, else screw |
| **Direction** | head (the end outside its fragment) → tip (the end inside). K-wires, with both ends outside the bone, take the screws' mean direction |
| **ID, K-wires** | K1, K2, … from distal to proximal |
| **ID, screws** | S*n* from the number in the body's name (*Cylinder 3* → S3; text in brackets is ignored); no number or a number already used → the next free one |

OK is refused when an ID is empty or repeated, or when a line elsewhere in the design
already has it: two lines with one ID would confuse the planner's Sync.

## Install

1. Clone or copy this folder anywhere.
2. Run `powershell -File install.ps1`. It copies the add-in to
   `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\CylinderTrajectories`.
3. In Fusion: **Utilities → ADD-INS → Scripts and Add-Ins → Add-Ins**, select
   **CylinderTrajectories**, keep *Run on Startup* ticked, and press **Run**.
4. The button appears in the **PSI** toolbar tab, **Implant** panel (next to the Solid,
   Surface, Mesh… tabs at the top).

No extra Python packages are needed.

## How it works

1. Each picked body is checked: exactly one cylindrical face and two flat end faces.
   Anything else is listed as skipped, with the reason.
2. A **new sketch** is made on the XY plane. Its lines are 3D lines.
3. Both base edges of every cylinder are **included** (Include, as in the UI). Bases stored
   as circles and as ellipses both work. The included curve's centre is checked against
   where the cylinder's axis meets that end's plane, and the axis point is used if they
   differ by more than 0.01 mm.
4. A **line** from centre to centre, head → tip, per cylinder.
5. Everything the include brought in (curves and their points) is **deleted**, so only the
   lines are left.
6. Each line is **tagged** with `traj_id`, `fragment` and `role`.

Inside / outside a mesh fragment is decided by ray parity along +x, with the triangles
bucketed in a (y, z) grid; a solid fragment uses Fusion's point containment.

## Repository layout

| Path | |
|---|---|
| `CylinderTrajectories.py` | add-in shell: lifecycle, toolbar button, events |
| `ct_core.py` | the dialog, the sketch and the tags; re-imported on every command |
| `ct_geom.py` | pure geometry (no Fusion): inside test, fragment, role, direction, IDs |
| `psi_tab.py` | the PSI toolbar tab shared by the add-ins of the suite (identical copy) |
| `install.ps1` | copies the add-in into Fusion's AddIns folder |
| `resources/CylinderTrajectories/` | toolbar icons |
| `tools/make_icons.py` | draws the icons |
| `tests/test_geom.py` | offline tests of `ct_geom.py` |

## Tests

Offline: `python tests/test_geom.py` (Python 3, no Fusion). It covers the inside test on a
box and a sphere, names → numbers, role guesses, and the fragment / direction / ID rules on
boxes, including a line crossing both fragments.

Inside Fusion, in a throwaway document, on 12 converted screw and K-wire cylinders and two
mesh fragments of a distal radius case:
- every line equal to hand-drawn ones, to 0.0000 mm, with the same IDs, roles and
  fragments;
- the sketch left with only the 12 lines; included centres within 1e-13 mm of the axis
  centres;
- the dialog prefilled, an ID and a fragment changed in the table and applied;
- a second run with the same IDs refused;
- the Osteotomy Planner reading all 12 tags.

## Known limits

- **Only plain cylinders**: one round face and two flat ends. Chamfered or capped bodies are
  skipped.
- **Mesh fragments must be closed** for the inside test. An open mesh can give wrong
  fragments; check the table.
- **The direction of a K-wire** that is outside the bone at both ends follows the screws'.
  With no screws it stays as drawn.
- **Lines are not linked to the cylinders.** Changing a cylinder later doesn't move its
  line; delete the sketch and run the add-in again.
- **Tags of deleted lines stay in the design** (Fusion keeps attributes with no parent).
  They are ignored, as the planner ignores them.

## Licence

MIT. See `LICENSE`.
