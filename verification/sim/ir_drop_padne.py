"""TR-007: DC IR drop (power integrity) with padne (2.5-D FEM on the real copper of all 6 layers + vias).

Works on a COPY of the Rev B project (evidence/TR-007/project); the design itself is never modified.
Sources are ideal voltages at the regulator outputs / battery pads; loads are DC current sinks at each consumer's
supply and ground pads (worst-case flight: 5 V rail ~2.6 A, 3.3 V rail ~0.6 A, battery 0.6 A into the buck).
Reported: supply-to-ground voltage at every load vs. the source (= copper drop on supply AND ground paths).

  ~/sim-tools/padne-venv/bin/python ir_drop_padne.py
"""
import glob
import os
import pickle
import shutil
import subprocess
import sys
import uuid

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, "..", "..", "..", "RevB"))
OUT = os.path.join(HERE, "..", "evidence", "TR-007")
PROJ = os.path.join(OUT, "project")
PADNE = os.path.expanduser("~/sim-tools/padne-venv/bin/padne")

SOURCES = [  # (name, pos pad, neg pad, volts)
    ("VBAT 6S", "J20.1", "C1.2", 25.2),       # J21 GND pad centre sits on a stitching via; C1 = VBAT input cap
    ("+5V buck out", "C6.1", "C6.2", 5.016),   # output cap at L1 (L1.2 centre is a via)
    ("+3V3 LDO out", "U2.1", "U2.3", 3.3),
]
LOADS = [    # (name, +pad(s), -pad(s), amps)
    ("U1 buck input (VBAT)", "U1.2,U1.3", "U1.1", 0.60),
    ("J3 GPS1 5V", "J3.1", "J3.10", 0.25),
    ("J4 TELEM1 5V", "J4.1", "J4.6", 0.30),
    ("J6 RC IN 5V", "J6.1", "J6.5", 0.15),
    ("J7 CAN1 5V", "J7.1", "J7.4", 0.25),
    ("J8 I2C 5V", "J8.1", "J8.4", 0.10),
    ("J9 CAM 5V", "J9.1", "J9.3", 1.00),
    ("U2 LDO input", "U2.4,U2.6", "U2.3,U2.7", 0.45),
    ("U31 CAN xcvr 5V", "U31.3", "U31.2", 0.07),
    ("U3 sensor LDO in", "U3.1", "U3.2", 0.02),
    ("U10 MCU VDD", "U10.1,U10.19,U10.32,U10.48,U10.64", "U10.12,U10.18,U10.63", 0.12),
    ("U32 ESP32 3V3 (TX peak)", "U32.3", "U32.1,U32.2", 0.35),
    ("J31 microSD 3V3", "J31.4", "J31.6", 0.10),
    ("U22 baro 3V3", "U22.1,U22.2", "U22.3", 0.005),
    ("U23 compass 3V3", "U23.2,U23.7", "U23.5", 0.005),
]


def prepare():
    if os.path.isdir(PROJ):
        shutil.rmtree(PROJ)
    os.makedirs(PROJ)
    for f in glob.glob(os.path.join(SRC, "*")):
        if f.endswith((".kicad_pro", ".kicad_pcb", ".kicad_sch", ".kicad_sym", "-lib-table")):
            shutil.copy(f, PROJ)
        elif f.endswith(".pretty"):
            shutil.copytree(f, os.path.join(PROJ, os.path.basename(f)))
    lines = []
    for n, p, m, v in SOURCES:
        lines.append(f"!padne VOLTAGE v={v}V p={p} n={m}")
    for n, p, m, a in LOADS:
        c = " coupling=0.001" if ("," in p or "," in m) else ""
        lines.append(f"!padne CURRENT i={a}A f={p} t={m}{c}")
    probe = sorted({pad for _, p, m, _ in SOURCES + [(a, b, c, d) for a, b, c, d in LOADS] for pad in (p + "," + m).split(",")})
    lines.append("!padne PROBE p=" + ",".join(probe))
    root = os.path.join(PROJ, "stm32_fc_revb.kicad_sch")
    s = open(root).read().rstrip()
    assert s.endswith(")")
    texts = ""
    for k, l in enumerate(lines):
        texts += (f'\t(text "{l}" (exclude_from_sim no) (at 20 {250 + 4 * k} 0) '
                  f'(effects (font (size 1.27 1.27)) (justify left bottom)) (uuid "{uuid.uuid4()}"))\n')
    open(root, "w").write(s[:-1] + texts + ")\n")
    return lines


def pad_points():
    import pcbnew
    b = pcbnew.LoadBoard(os.path.join(PROJ, "stm32_fc_revb.kicad_pcb"))
    pts = {}
    for f in b.GetFootprints():
        for p in f.Pads():
            key = f"{f.GetReference()}.{p.GetNumber()}"
            lay = "B.Cu" if p.IsOnLayer(pcbnew.B_Cu) and not p.IsOnLayer(pcbnew.F_Cu) else "F.Cu"
            pts.setdefault(key, (pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y), lay))
    return pts


def potential(sol, x, y, layer):
    best = (1e9, None)
    for li, ls in enumerate(sol.layer_solutions):
        if sol.problem.layers[li].name != layer:
            continue
        for m, pot in zip(ls.meshes, ls.potentials):
            for v in m.vertices:
                d = (v.p.x - x) ** 2 + (v.p.y - y) ** 2
                if d < best[0]:
                    best = (d, pot.values[v.i])
    return best[1], best[0] ** 0.5


def main():
    directives = prepare()
    open(os.path.join(OUT, "directives.txt"), "w").write("\n".join(directives) + "\n")
    sol_path = os.path.join(OUT, "solution.padne")
    r = subprocess.run([PADNE, "solve", os.path.join(PROJ, "stm32_fc_revb.kicad_pro"), sol_path],
                       capture_output=True, text=True)
    open(os.path.join(OUT, "padne.log"), "w").write(r.stdout + r.stderr)
    if r.returncode:
        sys.exit("padne failed:\n" + (r.stdout + r.stderr)[-3000:])
    sol = pickle.load(open(sol_path, "rb"))
    pts = pad_points()

    def vpad(spec):
        vals = []
        for pad in spec.split(","):
            x, y, lay = pts[pad]
            v, d = potential(sol, x, y, lay)
            vals.append(v)
        return float(np.mean(vals))

    out = [f"padne DC IR drop, Rev B worst-case flight loads; solver residual {sol.solver_info.relative_residual:.2e}"]
    src_v = {}
    for n, p, m, v in SOURCES:
        src_v[n] = vpad(p) - vpad(m)
        out.append(f"source {n:16s}: {src_v[n]:7.4f} V (set {v} V)")
    out.append("load                              V(+)-V(-) [V]   drop vs source [mV]   drop [%]")
    rail = lambda n: "VBAT 6S" if "VBAT" in n else ("+3V3 LDO out" if any(k in n for k in ("3V3", "MCU", "baro", "compass")) else "+5V buck out")
    for n, p, m, a in LOADS:
        vl = vpad(p) - vpad(m)
        s = rail(n)
        drop = (src_v[s] - vl) * 1000
        out.append(f"{n:32s} {vl:9.4f}        {drop:8.2f}            {drop / 10 / src_v[s]:6.3f}")
    txt = "\n".join(out)
    open(os.path.join(OUT, "summary.txt"), "w").write(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
