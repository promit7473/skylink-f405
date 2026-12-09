"""TR-005 (part 2): full-wave FDTD (openEMS) characteristic impedance of a top-layer microstrip on JLC06161H-3313.

Line on L1 over the solid GND plane L2: prepreg 3313, h = 0.0994 mm, Dk 4.1; copper 35 um (+plating ignored); width w.
Two MSL ports (openEMS AddMSLPort) on a 12 mm line; Z0 = U/I at port 1 (feed-line impedance), 0.1-3 GHz.
Run with the openEMS venv:  ~/opt/openEMS/venv/bin/python msl_openems.py [w_mm ...]   (default 0.2 0.15)
"""
import os
import sys

import numpy as np
from CSXCAD import ContinuousStructure
from openEMS import openEMS
from openEMS.physical_constants import C0

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "evidence", "TR-005_openems")
os.makedirs(OUT, exist_ok=True)
UNIT = 1e-6                      # um
H, ER, TCU = 99.4, 4.1, 35.0     # um
LEN, WIDTH_SUB = 12000.0, 4000.0
F0, FC = 1.5e9, 1.5e9            # gaussian centre / cut-off -> 0..3 GHz


def run(w):
    sim = os.path.join(OUT, f"w{int(w * 1000)}um")
    os.makedirs(sim, exist_ok=True)
    fdtd = openEMS(NrTS=300000, EndCriteria=1e-4)
    fdtd.SetGaussExcite(F0, FC)
    fdtd.SetBoundaryCond(["PML_8", "PML_8", "MUR", "MUR", "PEC", "MUR"])
    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    mesh = csx.GetGrid()
    mesh.SetDeltaUnit(UNIT)
    wum = w * 1000.0
    res = 100.0                                          # um along the line (lambda/400 at 3 GHz)
    third = wum / 3
    mesh.AddLine("x", np.arange(-LEN / 2, LEN / 2 + 1, res))
    ys = [-WIDTH_SUB / 2, WIDTH_SUB / 2] + list(np.linspace(-wum / 2 + third / 3, wum / 2 - third / 3, 5)) + \
         [-wum / 2 - 2 * third / 3, wum / 2 + 2 * third / 3]
    mesh.AddLine("y", ys)
    mesh.SmoothMeshLines("y", 120.0, 1.3)
    mesh.AddLine("z", list(np.linspace(0, H, 6)) + [H + TCU, 1500])
    mesh.SmoothMeshLines("z", 120.0, 1.3)
    print("mesh cells:", len(mesh.GetLines("x")) * len(mesh.GetLines("y")) * len(mesh.GetLines("z")), flush=True)
    sub = csx.AddMaterial("prepreg3313", epsilon=ER)
    sub.AddBox([-LEN / 2, -WIDTH_SUB / 2, 0], [LEN / 2, WIDTH_SUB / 2, H])
    cu = csx.AddMetal("trace")
    res = 100.0
    ports = []
    pl = 2000.0
    ports.append(fdtd.AddMSLPort(1, cu, [-LEN / 2, -wum / 2, H], [-LEN / 2 + pl, wum / 2, 0], "x", "z",
                                 excite=-1, FeedShift=3 * res, MeasPlaneShift=0.75 * pl, priority=10))
    cu.AddBox([-LEN / 2 + pl, -wum / 2, H], [LEN / 2 - pl, wum / 2, H], priority=10)
    ports.append(fdtd.AddMSLPort(2, cu, [LEN / 2, -wum / 2, H], [LEN / 2 - pl, wum / 2, 0], "x", "z",
                                 MeasPlaneShift=0.75 * pl, priority=10))
    fdtd.Run(sim, cleanup=True, verbose=0)
    f = np.linspace(0.1e9, 3e9, 59)
    for p in ports:
        p.CalcPort(sim, f, ref_impedance=50)
    z = ports[0].uf_tot / ports[0].if_tot
    s11 = ports[0].uf_ref / ports[0].uf_inc
    s21 = ports[1].uf_ref / ports[0].uf_inc
    np.savetxt(os.path.join(sim, "z0.csv"), np.c_[f, z.real, z.imag, 20 * np.log10(abs(s11)), 20 * np.log10(abs(s21))],
               delimiter=",", header="f_Hz,Re_Z0,Im_Z0,S11_dB,S21_dB")
    sel = (f >= 0.3e9) & (f <= 2.5e9)
    return float(np.median(z.real[sel])), float(np.min(z.real[sel])), float(np.max(z.real[sel])), float(np.median(20 * np.log10(abs(s21[sel]))))


def main():
    ws = [float(a) for a in sys.argv[1:]] or [0.2, 0.15]
    lines = ["openEMS FDTD microstrip on JLC06161H-3313 L1 (h 99.4 um, Dk 4.1), 0.3-2.5 GHz"]
    for w in ws:
        med, lo, hi, s21 = run(w)
        lines.append(f"w {w:.3f} mm: Z0 median {med:5.1f} ohm (range {lo:5.1f}-{hi:5.1f}), S21 (50 ohm ref) {s21:5.2f} dB")
    txt = "\n".join(lines)
    open(os.path.join(OUT, "summary.txt"), "w").write(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
