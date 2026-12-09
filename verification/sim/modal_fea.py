"""TR-004: modal FEA of the Rev B board (gmsh mesh + CalculiX *FREQUENCY).

Model: 1.558 mm FR-4 plate (JLC06161H-3313 stack, copper smeared into the laminate density), quadratic shell elements,
4 M3 holes; heavy parts as local added mass over their courtyards (positions read from the KiCad board), the rest of
the populated mass smeared. Boundary: standoff/washer annulus (r <= 2.75 mm) clamped = hard mount on the F450 plate.
Outputs: first 6 natural frequencies and each mode's normalised out-of-plane amplitude at the two IMUs.

  PYTHONPATH=/usr/lib/python3/dist-packages /usr/bin/python3 modal_fea.py
Writes work files to ../evidence/TR-004/ (mesh, .inp deck, .dat/.frd results, summary.txt).
"""
import math
import os
import re
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
MOUNT = sys.argv[1] if len(sys.argv) > 1 else "clamped"     # clamped (rotations fixed) | pinned (rotations free)
OUT = os.path.join(HERE, "..", "evidence", "TR-004", MOUNT)
BOARD = os.path.join(HERE, "..", "..", "..", "RevB", "stm32_fc_revb.kicad_pcb")
os.makedirs(OUT, exist_ok=True)

T = 1.558                     # mm
E, NU = 22000.0, 0.15         # N/mm^2 (MPa), FR-4 flexural
RHO_LAM = 1.95e-9             # t/mm^3: FR-4 1.85 + copper of 6 layers smeared (~0.1)
X0, Y0, S = 72.5, 72.5, 55.0
HOLES = [(76.0, 76.0), (124.0, 76.0), (76.0, 124.0), (124.0, 124.0)]
R_HOLE, R_CLAMP = 1.6, 2.75
IMUS = {"U20 BMI088": (97.5, 106.0), "U21 ICM-42688-P": (104.5, 106.0)}
# heavy parts (grams, estimates from datasheets / typical part weights); everything else is smeared
HEAVY_G = {"U32": 1.10, "J31": 0.75, "J30": 0.60, "U10": 0.35, "L1": 0.30, "J1": 0.30, "J2": 0.30, "J3": 0.35,
           "J4": 0.20, "J5": 0.20, "J6": 0.18, "J7": 0.16, "J8": 0.16, "J9": 0.14, "D1": 0.10, "U1": 0.08}
OTHER_G = 1.2                 # ~110 small passives/ICs


def courtyards():
    import pcbnew
    b = pcbnew.LoadBoard(BOARD)
    out = {}
    for f in b.GetFootprints():
        ref = f.GetReference()
        if ref in HEAVY_G:
            bb = f.GetBoundingBox(False, False)
            mm = pcbnew.ToMM
            out[ref] = (mm(bb.GetX()), mm(bb.GetY()), mm(bb.GetRight()), mm(bb.GetBottom()))
    return out


def mesh():
    geo = os.path.join(OUT, "board.geo")
    lines = ["SetFactory(\"OpenCASCADE\");", f"Rectangle(1) = {{{X0}, {Y0}, 0, {S}, {S}, 2.0}};"]
    for i, (x, y) in enumerate(HOLES):
        lines += [f"Disk({10 + i}) = {{{x}, {y}, 0, {R_HOLE}}};", f"Disk({20 + i}) = {{{x}, {y}, 0, {R_CLAMP}}};"]
    lines += ["BooleanDifference(100) = { Surface{1}; Delete; }{ Surface{10,11,12,13}; Delete; };",
              "BooleanFragments{ Surface{100}; Delete; }{ Surface{20,21,22,23}; Delete; }",
              "Mesh.CharacteristicLengthMax = 1.2;", "Mesh.CharacteristicLengthMin = 0.4;",
              "Mesh.ElementOrder = 2;", "Mesh.SecondOrderIncomplete = 0;", "Mesh.MshFileVersion = 2.2;"]
    open(geo, "w").write("\n".join(lines) + "\n")
    msh = os.path.join(OUT, "board.msh")
    r = subprocess.run(["gmsh", geo, "-2", "-o", msh], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stdout[-2000:] + r.stderr[-2000:])
    # parse msh2: nodes + 6-node triangles (type 9)
    txt = open(msh).read()
    nb = txt[txt.index("$Nodes") + 7:txt.index("$EndNodes")].split("\n")
    nodes = {}
    for l in nb[1:]:
        p = l.split()
        if len(p) == 4:
            nodes[int(p[0])] = (float(p[1]), float(p[2]))
    eb = txt[txt.index("$Elements") + 10:txt.index("$EndElements")].split("\n")
    tris = []
    for l in eb[1:]:
        p = l.split()
        if len(p) > 3 and p[1] == "9":
            ntag = int(p[2])
            tris.append([int(v) for v in p[3 + ntag:]])
    return nodes, tris


def main():
    cy = courtyards()
    nodes, tris = mesh()
    area_board = S * S - 4 * math.pi * R_HOLE ** 2
    smear = OTHER_G * 1e-6 / (area_board * T)            # t/mm^3 added everywhere
    # element density: laminate + smeared + heavy part mass over its courtyard
    region_area = {}
    cent = []
    for e in tris:
        xs = [nodes[n][0] for n in e[:3]]
        ys = [nodes[n][1] for n in e[:3]]
        cx, cyy = sum(xs) / 3, sum(ys) / 3
        a = 0.5 * abs((xs[1] - xs[0]) * (ys[2] - ys[0]) - (xs[2] - xs[0]) * (ys[1] - ys[0]))
        cent.append((cx, cyy, a))
        for ref, (x0, y0, x1, y1) in cy.items():
            if x0 <= cx <= x1 and y0 <= cyy <= y1:
                region_area[ref] = region_area.get(ref, 0) + a
    dens = []
    for (cx, cyy, a) in cent:
        d = RHO_LAM + smear
        for ref, (x0, y0, x1, y1) in cy.items():
            if x0 <= cx <= x1 and y0 <= cyy <= y1 and region_area.get(ref):
                d += HEAVY_G[ref] * 1e-6 / (region_area[ref] * T)
        dens.append(d)
    # group densities into bins (CalculiX needs one material per set)
    bins = sorted(set(round(d, 13) for d in dens))
    inp = os.path.join(OUT, "modal.inp")
    with open(inp, "w") as f:
        f.write("*HEADING\nRev B FC board modal analysis (TR-004)\n*NODE, NSET=NALL\n")
        for n, (x, y) in nodes.items():
            f.write(f"{n}, {x:.5f}, {y:.5f}, 0.0\n")
        sets = {b: [] for b in bins}
        for i, (e, d) in enumerate(zip(tris, dens)):
            sets[round(d, 13)].append(i + 1)
        for k, b in enumerate(bins):
            f.write(f"*ELEMENT, TYPE=S6, ELSET=E{k}\n")
            for i in sets[b]:
                e = tris[i - 1]
                f.write(f"{i}, {', '.join(map(str, e))}\n")
        clamp = [n for n, (x, y) in nodes.items() if any(math.hypot(x - hx, y - hy) <= R_CLAMP + 1e-6 for hx, hy in HOLES)]
        f.write("*NSET, NSET=CLAMP\n" + "\n".join(map(str, clamp)) + "\n")
        for k, b in enumerate(bins):
            f.write(f"*MATERIAL, NAME=M{k}\n*ELASTIC\n{E}, {NU}\n*DENSITY\n{b:.6e}\n")
            f.write(f"*SHELL SECTION, ELSET=E{k}, MATERIAL=M{k}\n{T}\n")
        f.write(f"*BOUNDARY\nCLAMP, 1, {6 if MOUNT == 'clamped' else 3}, 0.0\n*STEP\n*FREQUENCY\n6\n*NODE FILE\nU\n*END STEP\n")
    r = subprocess.run(["ccx", "-i", "modal"], cwd=OUT, capture_output=True, text=True)
    dat = open(os.path.join(OUT, "modal.dat")).read()
    freqs = [float(m.group(1)) for m in re.finditer(r"^\s+\d+\s+[-\d.E+]+\s+[-\d.E+]+\s+([-\d.E+]+)\s+[-\d.E+]+\s*$",
                                                      dat[dat.index("E I G E N V A L U E   O U T P U T"):], re.M)][:6]
    # mode shapes from .frd: out-of-plane U3 at IMU nodes
    frd = open(os.path.join(OUT, "modal.frd")).read().split("\n")
    shapes, cur = [], None
    fnodes, ingeo = {}, False                 # expanded (3D) node coordinates from the frd geometry block
    for l in frd:
        if l.startswith("    2C"):
            ingeo = True
        elif ingeo and l.startswith(" -1"):
            fnodes[int(l[3:13])] = (float(l[13:25]), float(l[25:37]))
        elif ingeo and l.startswith(" -3"):
            break
    for l in frd:
        if l.startswith(" -4  DISP"):
            cur = {}
            shapes.append(cur)
        elif cur is not None and l.startswith(" -1") and len(l) > 13:
            nid = int(l[3:13])
            vals = [float(l[13 + 12 * i:25 + 12 * i]) for i in range(3)]
            cur[nid] = vals[2]
        elif l.startswith(" -3"):
            cur = None
    imu_nodes = {k: min(fnodes, key=lambda n: (fnodes[n][0] - x) ** 2 + (fnodes[n][1] - y) ** 2) for k, (x, y) in IMUS.items()}
    total_g = (RHO_LAM * area_board * T) * 1e6 + OTHER_G + sum(HEAVY_G.values())
    lines = [f"Rev B modal FEA: {len(nodes)} nodes, {len(tris)} S6 elements, board+parts mass {total_g:.1f} g, mount: {MOUNT} standoff annuli r<={R_CLAMP} mm",
             "mode  f [Hz]   |U3| at IMUs (normalised to mode max)"]
    for i, fr in enumerate(freqs):
        sh = shapes[i] if i < len(shapes) else {}
        mx = max(abs(v) for v in sh.values()) if sh else 1
        imu = "  ".join(f"{k.split()[0]} {abs(sh.get(n, 0)) / mx:4.2f}" for k, n in imu_nodes.items())
        lines.append(f"{i + 1:4d}  {fr:7.0f}   {imu}")
    txt = "\n".join(lines)
    open(os.path.join(OUT, "summary.txt"), "w").write(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
