"""TR-008: steady-state board thermal screening (2-D compact model, finite differences).

  -d/dx(k t dT/dx) - d/dy(k t dT/dy) + (h_top + h_bot) (T - Ta) = q''(x, y)

k t  : in-plane sheet conductance of the 6-layer stack from copper coverage (copper 385 W/mK, FR-4 0.3 W/mK)
h    : convection per face — still air (bench) and prop-wash (hover) cases
q''  : part dissipation spread over each part's courtyard (positions read from the KiCad board)
Gives board temperature under each part (junction = board + P * theta_jb, theta_jb from datasheets, listed below).
Screening model: no radiation, no standoff conduction (conservative). Confirm with a thermal camera (TR-008 bench).

  PYTHONPATH=/usr/lib/python3/dist-packages /usr/bin/python3 thermal_2d.py
"""
import os

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "evidence", "TR-008")
BOARD = os.path.join(HERE, "..", "..", "..", "RevB", "stm32_fc_revb.kicad_pcb")
os.makedirs(OUT, exist_ok=True)

X0, Y0, S, DX = 72.5, 72.5, 55.0, 0.25            # mm
TA = 40.0                                         # ambient (hot day, inside a canopy), degC
# copper layers: (thickness mm, coverage)
CU = [(0.035, 0.40), (0.0152, 0.90), (0.0152, 0.15), (0.0152, 0.15), (0.0152, 0.85), (0.035, 0.35)]
KT = sum(385.0 * t * c for t, c in CU) * 1e-3 + 0.3 * 1.45e-3       # W/K (sheet conductance k*t, metres)
# worst-case flight dissipation (W) and junction-to-board resistance theta_jb (K/W, datasheet / typical)
LOSS = {
    "U1":  (1.10, 12.0, "LMR33630 buck, 25 V -> 5 V @ 3 A, eta ~88 % (IC share of loss)"),
    "L1":  (0.35, 0.0,  "buck inductor DCR + core"),
    "D1":  (0.30, 15.0, "input reverse-polarity Schottky, ~0.75 A x 0.4 V"),
    "U2":  (0.45, 25.0, "TLV75733 LDO, 5 -> 3.3 V @ 0.26 A"),
    "U10": (0.30, 25.0, "STM32F405 @ 168 MHz"),
    "U32": (0.35, 10.0, "ESP32-C3 module, WiFi average"),
    "U3":  (0.02, 60.0, "AP2112K sensor LDO"),
    "U31": (0.05, 20.0, "TJA1051 CAN transceiver"),
}
SENSORS = ["U20", "U21", "U22", "U23"]            # IMUs, baro, compass: report their temperature


def parts():
    import pcbnew
    b = pcbnew.LoadBoard(BOARD)
    mm = pcbnew.ToMM
    out = {}
    for f in b.GetFootprints():
        bb = f.GetBoundingBox(False, False)
        out[f.GetReference()] = (mm(bb.GetX()), mm(bb.GetY()), mm(bb.GetRight()), mm(bb.GetBottom()))
    return out


def solve(h_face, boxes, ta, scale):
    n = int(round(S / DX))
    d = DX * 1e-3
    N = n * n
    idx = lambda i, j: i * n + j
    q = np.zeros(N)
    for ref, (p, _, _) in LOSS.items():
        p *= scale.get(ref, 1.0)
        x0, y0, x1, y1 = boxes[ref]
        cells = [(i, j) for i in range(n) for j in range(n)
                 if x0 <= X0 + (j + 0.5) * DX <= x1 and y0 <= Y0 + (i + 0.5) * DX <= y1]
        for (i, j) in cells:
            q[idx(i, j)] += p / len(cells)
    rows, cols, vals = [], [], []
    g = KT                                        # conductance between neighbours (k t * d / d)
    hc = 2 * h_face * d * d                       # both faces
    for i in range(n):
        for j in range(n):
            k = idx(i, j)
            diag = hc
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ii, jj = i + di, j + dj
                if 0 <= ii < n and 0 <= jj < n:
                    rows.append(k); cols.append(idx(ii, jj)); vals.append(-g)
                    diag += g
            rows.append(k); cols.append(k); vals.append(diag)
    A = sp.csr_matrix((vals, (rows, cols)), shape=(N, N))
    T = spla.spsolve(A, q) + ta
    return T.reshape(n, n), n


def box_max(T, n, box):
    x0, y0, x1, y1 = box
    sel = [(i, j) for i in range(n) for j in range(n)
           if x0 <= X0 + (j + 0.5) * DX <= x1 and y0 <= Y0 + (i + 0.5) * DX <= y1]
    return max(T[i, j] for i, j in sel), np.mean([T[i, j] for i, j in sel])


def main():
    boxes = parts()
    lines = [f"Rev B thermal screening: sheet conductance k*t = {KT:.4f} W/K (k_eff {KT / 1.558e-3:.1f} W/mK in-plane), "
             f"ambient {TA} C, total dissipation {sum(v[0] for v in LOSS.values()):.2f} W"]
    typical = {"U1": 0.40, "L1": 0.15, "D1": 0.35, "U2": 1.0}      # 5 V load ~1 A, 4S
    cases = (("A worst bench: 40 C, still air h=10, 5 V @ 3 A from 6S", 10.0, 40.0, {}, "worst"),
             ("B typical bench: 25 C, still air h=10, 5 V @ ~1 A from 4S", 10.0, 25.0, typical, "typical"),
             ("C hover: 40 C, prop-wash h=40, 5 V @ 3 A from 6S", 40.0, 40.0, {}, "hover"))
    for name, h, ta, scale, tag in cases:
        T, n = solve(h, boxes, ta, scale)
        lines.append(f"\n== {name}: board max {T.max():.1f} C, min {T.min():.1f} C")
        for ref, (p, th, why) in LOSS.items():
            tb, _ = box_max(T, n, boxes[ref])
            p *= scale.get(ref, 1.0)
            lines.append(f"  {ref:4s} board {tb:6.1f} C  junction ~{tb + p * th:6.1f} C   ({why})")
        tl = []
        for ref in SENSORS:
            tb, tm = box_max(T, n, boxes[ref])
            tl.append(tm)
            lines.append(f"  {ref:4s} sensor board temperature {tm:6.1f} C")
        lines.append(f"  IMU U20-U21 temperature difference {abs(tl[0] - tl[1]):.2f} K")
        np.save(os.path.join(OUT, f"T_{tag}.npy"), T)
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            fig, ax = plt.subplots(figsize=(6, 5))
            im = ax.imshow(T, origin="upper", extent=[X0, X0 + S, Y0 + S, Y0], cmap="inferno")
            for ref in list(LOSS) + SENSORS:
                x0, y0, x1, y1 = boxes[ref]
                ax.add_patch(plt.Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, ec="cyan", lw=0.6))
                ax.text(x0, y0 - 0.3, ref, color="cyan", fontsize=6)
            fig.colorbar(im, label="board temperature [C]")
            ax.set_title(f"Rev B board temperature, {name}", fontsize=8)
            ax.set_xlabel("x [mm]"); ax.set_ylabel("y [mm]")
            fig.tight_layout(); fig.savefig(os.path.join(OUT, f"thermal_{tag}.png"), dpi=150); plt.close(fig)
        except ImportError:
            pass
    txt = "\n".join(lines)
    open(os.path.join(OUT, "summary.txt"), "w").write(txt + "\n")
    print(txt)


if __name__ == "__main__":
    main()
