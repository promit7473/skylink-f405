"""Rev C USB High-Speed differential-pair router.

Freerouting routes D+ and D- as unrelated nets (skews of 60-300 ps); USB 2.0 HS needs coupled 90 ohm pairs matched
within 25 ps. This router rips up the six HS pairs and re-routes each connection as a true pair:
  1. A* on a 0.1 mm grid (4 signal layers + vias) for the pair CENTRELINE, with foreign obstacles dilated by the pair's
     half-width so the two traces fit (obstacle map from maze.build, same clearances as the maze router).
  2. The centreline is split into two parallel 0.18 mm traces at +-0.19 mm (0.20 mm gap -> ~90 ohm, stackup_netclass.py);
     layer changes become a via pair across the direction of travel.
  3. The pair starts/ends within 2.2 mm of each pad pair (or within 1 mm of an approach point, any layer); each pad is
     then joined to its pair end by maze.py's fine-grid A* (0.05 mm grid, fine-pitch clearances, no rip-up).
Usage:  PYTHONPATH=/usr/lib/python3/dist-packages /usr/bin/python3 pairroute.py <in.kicad_pcb> <out.kicad_pcb>
Also left to maze.py: USB-C B-row pins and the ESD's second pin of each line (short single-net joins).
"""
import heapq
import math
import os
import re
import shutil
import sys

import numpy as np
import pcbnew
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import maze  # noqa: E402
from fanout import PLANE_NETS  # noqa: E402

MM = pcbnew.FromMM
W, GAP = 0.18, 0.20
HALF = (W + GAP) / 2           # trace centre offset from the pair centreline
VIA_OFF = 0.33                  # via centre offset (0.45 mm vias, 0.21 mm apart)
G2 = 0.10                       # pair-router grid
EXTRA = HALF + W / 2 - maze.TRACK_W / 2   # how much fatter than a maze trace the pair is (each side)
START_R = 2.2
VIA_COST = 30
NODE_LIMIT = 1_500_000

# U44's HSD pins face away from U45 (same orientation): reach them from under U44's body (between its pin rows),
# so the D+/D- order is not mirrored. Ends with an approach point may start on any layer.
U44_BODY = (123.5, 117.75)
APPROACH_R = 1.0
PAIRS = {
    # order matters: RV_USB first (its U44 west pins get crowded by the under-U44 vias of USBC/RVH otherwise);
    # LTE (52 mm, hub west pins 3/4) before CAM (hub pins 1/2), else the CAM lines box in the LTE pins
    "RV_USB": [(("U40", "27", "26"), ("U44", "3", "4"))],
    "HUB_UP": [(("U42", "31", "30"), ("U45", "3", "4"))],
    # U45 -> U44 (USB-C and RVH) is hand-designed under both mux bodies: usb_mux_route.py
    # J30 -> U30 is hand-designed (usb_c_route.py); D+ leaves U30 at pin 4, D- at pin 6 (ESD channels swapped)
    "USBC": [(("U30", "4", "6"), ("U44", "9", "8"))],
    "LTE_USB": [(("U42", "4", "3"), ("U50", "69", "70"))],
    "CAM_USB": [(("U42", "2", "1"), ("J11", "3", "2"))],
}
DIRS = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0), (-1, -1, 1.414), (-1, 1, 1.414), (1, -1, 1.414), (1, 1, 1.414)]


def disk(r_cells):
    r = int(math.ceil(r_cells))
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    return x * x + y * y <= r_cells * r_cells


def fat_maps(g, pid):
    """Per-layer 'pair centreline may pass' masks and a 'via pair may sit' mask on the coarse grid."""
    k = int(round(G2 / maze.G))
    ny, nx = g.ny // k, g.nx // k
    free, own = {}, {}
    for l in maze.LAYERS:
        occ = g.occ[l][:ny * k, :nx * k]
        foreign = (occ != 0) & (occ != pid)
        foreign = ndimage.binary_dilation(foreign, structure=disk(EXTRA / maze.G))
        free[l] = ~foreign.reshape(ny, k, nx, k).any(axis=(1, 3))
        own[l] = (occ == pid).reshape(ny, k, nx, k).any(axis=(1, 3))
    vb = g.via_block[:ny * k, :nx * k]
    vforeign = ndimage.binary_dilation((vb != 0) & (vb != pid), structure=disk(VIA_OFF / maze.G))
    via_ok = ~vforeign.reshape(ny, k, nx, k).any(axis=(1, 3))
    for l in maze.LAYERS:
        via_ok &= free[l]
    return free, via_ok, ny, nx


def pad(board, ref, num):
    return [p for p in board.FindFootprintByReference(ref).Pads() if p.GetNumber() == num][0]


def end_cells(board, g, free, ends):
    ref, a, b = ends[:3]
    pa, pb = pad(board, ref, a), pad(board, ref, b)
    if len(ends) > 3:
        (mx, my), radius, layers = ends[3], APPROACH_R, maze.LAYERS
    else:
        mx = (pa.GetPosition().x + pb.GetPosition().x) / 2e6
        my = (pa.GetPosition().y + pb.GetPosition().y) / 2e6
        radius = START_R
        layers = ["B.Cu" if pa.IsOnLayer(pcbnew.B_Cu) and not pa.IsOnLayer(pcbnew.F_Cu) else "F.Cu"]
    ci, cj = (my - g.y0) / G2, (mx - g.x0) / G2
    r = int(radius / G2)
    cells = {}
    for layer in layers:
        L = maze.LAYERS.index(layer)
        for i in range(int(ci) - r, int(ci) + r + 1):
            for j in range(int(cj) - r, int(cj) + r + 1):
                d = math.hypot(i - ci, j - cj) * G2
                if d <= radius and 0 <= i < free[layer].shape[0] and 0 <= j < free[layer].shape[1] and free[layer][i, j]:
                    cells[(L, i, j)] = d * 4  # prefer starting close to the pads
    return cells, (pa, pb), None


def astar(free, via_ok, starts, goals):
    gi = np.array([k[1] for k in goals])
    gj = np.array([k[2] for k in goals])

    def h(i, j):
        return float(np.min(np.hypot(gi - i, gj - j)))

    openq, best, came = [], {}, {}
    for s, c in starts.items():
        best[s] = c
        heapq.heappush(openq, (c + h(s[1], s[2]), c, s))
    n = 0
    while openq and n < NODE_LIMIT:
        _, c, s = heapq.heappop(openq)
        if c > best.get(s, 1e18):
            continue
        n += 1
        if s in goals:
            path = [s]
            while path[-1] in came:
                path.append(came[path[-1]])
            return path[::-1], goals[s]
        L, i, j = s
        nbrs = []
        for di, dj, w in DIRS:
            ni, nj = i + di, j + dj
            if 0 <= ni < free[maze.LAYERS[L]].shape[0] and 0 <= nj < free[maze.LAYERS[L]].shape[1] \
                    and free[maze.LAYERS[L]][ni, nj]:
                nbrs.append(((L, ni, nj), w * maze.LAYER_COST[L]))
        if via_ok[i, j]:
            for L2 in range(len(maze.LAYERS)):
                if L2 != L:
                    nbrs.append(((L2, i, j), VIA_COST))
        for t, w in nbrs:
            nc = c + w
            if nc < best.get(t, 1e18):
                best[t] = nc
                came[t] = s
                heapq.heappush(openq, (nc + h(t[1], t[2]), nc, t))
    return None, None


def runs_of(path):
    runs, cur = [], [path[0]]
    for s in path[1:]:
        if s[0] != cur[-1][0]:
            runs.append(cur)
            cur = [s]
        else:
            cur.append(s)
    runs.append(cur)
    return runs


def corners(run):
    """Keep only direction changes."""
    pts = [(s[1], s[2]) for s in run]
    out = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1]):
            out.append(b)
    if len(pts) > 1:
        out.append(pts[-1])
    return out


def offset(poly, d):
    """Offset an x/y polyline by d (left of travel); miter joins."""
    if len(poly) < 2:
        return list(poly)
    out = []
    for k, p in enumerate(poly):
        ns = []
        if k > 0:
            ns.append(normal(poly[k - 1], p))
        if k < len(poly) - 1:
            ns.append(normal(p, poly[k + 1]))
        nx_, ny_ = sum(n[0] for n in ns), sum(n[1] for n in ns)
        L = math.hypot(nx_, ny_) or 1
        nx_, ny_ = nx_ / L, ny_ / L
        cosh = nx_ * ns[0][0] + ny_ * ns[0][1]
        s = d / max(cosh, 0.5)
        out.append((p[0] + nx_ * s, p[1] + ny_ * s))
    return out


def normal(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1
    return (-dy / L, dx / L)


def route_pair(board, g, netid, pair, conn, items):
    pid = netid[pair + "_DP"]
    free, via_ok, _, _ = fat_maps(g, pid)
    starts, (pa_p, pa_n), _ = end_cells(board, g, free, conn[0])
    goals, (pb_p, pb_n), _ = end_cells(board, g, free, conn[1])
    if not starts or not goals:
        return None, f"no free start/goal ({len(starts)}/{len(goals)})"
    path, _ = astar(free, via_ok, starts, goals)
    if not path:
        return None, "no path"
    xy = lambda i, j: (g.x0 + j * G2, g.y0 + i * G2)
    runs = runs_of(path)
    legs = {"P": [], "N": []}
    polys = []
    for r in runs:
        polys.append((maze.LAYERS[r[0][0]], [xy(i, j) for i, j in corners(r)]))
    # which side is D+: the side whose start lies nearer the D+ pad
    first = polys[0][1]
    pp = (pa_p.GetPosition().x / 1e6, pa_p.GetPosition().y / 1e6)
    sideL = offset(first, HALF)[0] if len(first) > 1 else first[0]
    sideR = offset(first, -HALF)[0] if len(first) > 1 else first[0]
    sP = HALF if math.dist(sideL, pp) <= math.dist(sideR, pp) else -HALF
    tracks = {"P": [], "N": []}
    for k, (lay, poly) in enumerate(polys):
        if len(poly) == 1:  # a via-only hop
            poly = [poly[0], poly[0]]
        for tag, s in (("P", sP), ("N", -sP)):
            tracks[tag].append((lay, offset(poly, s) if poly[0] != poly[-1] else [poly[0]]))
    # via pairs at layer changes
    vias = {"P": [], "N": []}
    for k in range(len(polys) - 1):
        a = polys[k][1]
        b = polys[k + 1][1]
        v = a[-1]
        ref = a[-2] if len(a) > 1 else (b[1] if len(b) > 1 else (v[0] - 1, v[1]))
        n = normal(ref, v) if ref != v else (0, 1)
        if len(a) == 1 and len(b) > 1:
            n = normal(v, b[1])
        for tag, s in (("P", sP), ("N", -sP)):
            vp = (v[0] + n[0] * VIA_OFF * (1 if s > 0 else -1), v[1] + n[1] * VIA_OFF * (1 if s > 0 else -1))
            vias[tag].append(vp)
            items.append({"net": pair + ("_DP" if tag == "P" else "_DM"), "via": list(vp), "d": maze.VIA_D,
                          "drill": maze.VIA_DRILL})
            # jog both layers' trace ends to the via
            tracks[tag][k] = (tracks[tag][k][0], tracks[tag][k][1] + [vp])
            tracks[tag][k + 1] = (tracks[tag][k + 1][0], [vp] + tracks[tag][k + 1][1])
    # no breakout legs: maze.py joins the pads to the pair ends with fine-pitch rules (and crosses layers when the
    # pad order at an end is the mirror of the pair's side order)
    for tag in ("P", "N"):
        net = pair + ("_DP" if tag == "P" else "_DM")
        for lay, pts in tracks[tag]:
            for a, b in zip(pts, pts[1:]):
                if math.dist(a, b) > 1e-4:
                    items.append({"net": net, "layer": lay, "w": W, "a": list(a), "b": list(b)})
    ends = {("P", 0): (pa_p, tracks["P"][0][0], tracks["P"][0][1][0]), ("N", 0): (pa_n, tracks["N"][0][0], tracks["N"][0][1][0]),
            ("P", 1): (pb_p, tracks["P"][-1][0], tracks["P"][-1][1][-1]), ("N", 1): (pb_n, tracks["N"][-1][0], tracks["N"][-1][1][-1])}
    return ends, f"ok, {len(runs) - 1} layer changes, centreline {sum(math.dist(a, b) for _, p in polys for a, b in zip(p, p[1:])):.1f} mm"


def fanout_pins(board, names, pins, max_r=1.8):
    """Give each (ref, pin) its own via a short F.Cu stub away, nearest legal spot first (maze clearance grid, USB
    width); tries pin orders until all fit. Returns {(ref, pin): (x, y)} of the vias; items are added locked."""
    import itertools
    netid = {n: k + 1 for k, n in enumerate(names)}
    In2 = maze.LAYERS.index("In2.Cu-SIG")
    for order in itertools.permutations(pins):
        tw = maze.TRACK_W
        maze.TRACK_W = W
        try:
            g = maze.build(board, netid)
        finally:
            maze.TRACK_W = tw
        items, vias = [], {}
        for ref, num in order:
            p = pad(board, ref, num)
            net, nid = p.GetNetname(), netid[p.GetNetname()]
            starts = maze.pad_cells(g, board, ref, num, nid)
            ci, cj = g.ij(p.GetPosition().x / 1e6, p.GetPosition().y / 1e6)
            r = int(max_r / maze.G)
            goals = []
            for i in range(ci - r, ci + r + 1):
                for j in range(cj - r, cj + r + 1):
                    if 0 <= i < g.ny and 0 <= j < g.nx and g.via_block[i, j] in (0, nid) \
                            and all(g.occ[l][i, j] in (0, nid) for l in maze.LAYERS):
                        goals.append((In2, i, j))
            path = maze.astar(g, nid, starts, goals) if goals else None
            if not path:
                break
            maze.commit_path(g, board, net, nid, path, items, False,
                             exact=((p.GetPosition().x / 1e6, p.GetPosition().y / 1e6), None))
            vias[(ref, num)] = [a["via"] for a in items if a.get("via") and a["net"] == net][-1]
        if len(vias) == len(pins):
            for a in items:
                a["locked"] = True
            maze.add_to_board(board, items)
            for t in board.GetTracks():
                if t.GetNetname() in {pad(board, r_, n_).GetNetname() for r_, n_ in pins}:
                    t.SetLocked(True)
            return vias
    return None


def route_legs(board, names, pair, ends):
    """Join each pad to its pair end with the fine-grid maze (0.05 mm, fine-pitch clearances, USB width).
    Both join orders are tried (D- first can block D+ and vice versa); the one with fewer failures is kept."""
    best = None
    for order in (("N", "P"), ("P", "N")):
        out, items = _legs(board, names, pair, ends, order)
        fails = sum("FAIL" in o for o in out)
        if best is None or fails < best[0]:
            best = (fails, out, items)
        if not fails:
            break
    maze.add_to_board(board, best[2])
    return " ".join(best[1])


def route_separate(board, names, pair, ends):
    best = None
    for order in (("P", "N"), ("N", "P")):
        netid = {n: k + 1 for k, n in enumerate(names)}
        tw = maze.TRACK_W
        maze.TRACK_W = W
        try:
            g = maze.build(board, netid)
        finally:
            maze.TRACK_W = tw
        out, items = [], []
        for tag in order:
            net = pair + ("_DP" if tag == "P" else "_DM")
            nid = netid[net]
            pa, pb = ends[(tag, 0)][0], ends[(tag, 1)][0]
            sa = maze.pad_cells(g, board, pa.GetParentFootprint().GetReference(), pa.GetNumber(), nid)
            sb = maze.pad_cells(g, board, pb.GetParentFootprint().GetReference(), pb.GetNumber(), nid)
            path = maze.astar(g, nid, sa, sb) if sa and sb else None
            if not path:
                out.append(f"{tag}=FAIL")
                continue
            maze.commit_path(g, board, net, nid, path, items, False,
                             exact=((pa.GetPosition().x / 1e6, pa.GetPosition().y / 1e6),
                                    (pb.GetPosition().x / 1e6, pb.GetPosition().y / 1e6)))
            out.append(f"{tag}=ok")
        fails = sum("FAIL" in o for o in out)
        if best is None or fails < best[0]:
            best = (fails, out, items)
        if not fails:
            break
    maze.add_to_board(board, best[2])
    return " ".join(best[1])


def _legs(board, names, pair, ends, order):
    netid = {n: k + 1 for k, n in enumerate(names)}
    tw = maze.TRACK_W
    maze.TRACK_W = W            # plan the joins at the real 0.18 mm width
    try:
        g = maze.build(board, netid)
    finally:
        maze.TRACK_W = tw
    out, items = [], []
    for (tag, side), (p, lay, pt) in sorted(ends.items(), key=lambda kv: (kv[0][1], order.index(kv[0][0]))):
        net = pair + ("_DP" if tag == "P" else "_DM")
        nid = netid[net]
        ref, num = p.GetParentFootprint().GetReference(), p.GetNumber()
        starts = maze.pad_cells(g, board, ref, num, nid)
        L = maze.LAYERS.index(lay)
        ci, cj = g.ij(pt[0], pt[1])
        goals = [(L, i, j) for i in range(ci - 2, ci + 3) for j in range(cj - 2, cj + 3)
                 if 0 <= i < g.ny and 0 <= j < g.nx and g.occ[lay][i, j] in (0, nid)]
        for (_, i, j) in goals:
            g.occ[lay][i, j] = nid
        if math.dist(pt, (p.GetPosition().x / 1e6, p.GetPosition().y / 1e6)) < 1e-3:
            out.append(f"{tag}{side}=0")
            continue
        path = maze.astar(g, nid, starts, goals) if starts and goals else None
        if not path:
            out.append(f"{tag}{side}=FAIL")
            continue
        maze.commit_path(g, board, net, nid, path, items, False,
                         exact=((p.GetPosition().x / 1e6, p.GetPosition().y / 1e6), tuple(pt)))
        out.append(f"{tag}{side}=ok")
    return out, items


def main():
    src, dst = sys.argv[1], sys.argv[2]
    board = pcbnew.LoadBoard(src)
    nets = [p + s for p in PAIRS for s in ("_DP", "_DM")]
    gone = [t for t in board.GetTracks() if t.GetNetname() in nets and not t.IsLocked()]  # hand-placed copper stays
    for t in gone:
        board.Remove(t)
    print("ripped", len(gone), "USB HS items")
    names = sorted({str(n) for n in board.GetNetsByName().keys() if str(n)})
    # hub west pins 1-4 (CAM D-/D+, LTE D-/D+): the two pairs cross right at the hub (CAM goes east, LTE north), so
    # both dive to the inner layers at once through their own via fan-out
    hub = fanout_pins(board, names, [("U42", "2"), ("U42", "3"), ("U42", "1"), ("U42", "4")])
    print("hub west fan-out vias:", hub)
    if hub:
        mid = lambda a, b: ((hub[a][0] + hub[b][0]) / 2, (hub[a][1] + hub[b][1]) / 2)
        PAIRS["LTE_USB"] = [(("U42", "4", "3", mid(("U42", "4"), ("U42", "3"))), ("U50", "69", "70"))]
        PAIRS["CAM_USB"] = [(("U42", "2", "1", mid(("U42", "2"), ("U42", "1"))), ("J11", "3", "2"))]
    for pair, conns in PAIRS.items():
        for conn in conns:
            netid = {n: k + 1 for k, n in enumerate(names)}
            netid[pair + "_DM"] = netid[pair + "_DP"]
            g = maze.build(board, netid)
            items = []
            ends, res = route_pair(board, g, netid, pair, conn, items)
            maze.add_to_board(board, items)
            if ends:
                res += "; legs " + route_legs(board, names, pair, ends)
            else:   # no room for a coupled pair: route the two lines separately (lengths matched afterwards)
                ends = {(t, sd): (pad(board, conn[sd][0], conn[sd][1 if t == "P" else 2]), None, None)
                        for t in ("P", "N") for sd in (0, 1)}
                res += "; separate lines " + route_separate(board, names, pair, ends)
            print(f"{pair:8s} {conn[0][0]}->{conn[1][0]}: {res}", flush=True)
    repair(board, names, dst)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(dst)


def repair(board, names, dst, rounds=4):
    """DRC repair loop: delete USB items that violate clearance, then re-join every open USB gap with the fine-grid
    maze (no rip-up of other nets)."""
    usb = {p + s for p in PAIRS for s in ("_DP", "_DM")}
    tmp = os.path.splitext(dst)[0] + "_repair.kicad_pcb"
    pro = os.path.join(HERE, "..", "stm32_fc_revc.kicad_pro")   # net-class rules for kicad-cli DRC
    shutil.copy(pro, os.path.splitext(tmp)[0] + ".kicad_pro")
    shutil.copy(os.path.splitext(pro)[0] + ".kicad_dru", os.path.splitext(tmp)[0] + ".kicad_dru")
    for rnd in range(rounds):
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        unc, _, viols = maze.drc_unconnected(board, tmp)
        by_uuid = {t.m_Uuid.AsString(): t for t in board.GetTracks()}
        bad = set()
        for v in viols:
            objs = [by_uuid.get(i.get("uuid")) for i in v["items"]]
            if not any(t is not None and t.GetNetname() in usb for t in objs):
                continue
            fanout = [t for t in objs if t is not None and t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() in PLANE_NETS]
            if fanout:   # a plane fanout via in the way: it moves (maze.py re-drops it), the USB copper stays
                bad.update(t.m_Uuid.AsString() for t in fanout)
            else:
                bad.update(t.m_Uuid.AsString() for t in objs if t is not None and t.GetNetname() in usb)
        for u in bad:
            t = by_uuid[u]
            if t.Type() == pcbnew.PCB_VIA_T and t.GetNetname() in PLANE_NETS:
                for s_ in [s_ for s_ in board.GetTracks() if s_.Type() != pcbnew.PCB_VIA_T
                           and s_.GetNetname() == t.GetNetname() and t.GetPosition() in (s_.GetStart(), s_.GetEnd())]:
                    board.Remove(s_)
            board.Remove(t)
        unc, _, _ = maze.drc_unconnected(board, tmp)
        gaps = [(re.search(r"\[([^\]]+)\]", x["items"][0]["description"]).group(1), x["items"]) for x in unc]
        gaps = [(n, it) for n, it in gaps if n in usb]
        print(f"repair {rnd}: removed {len(bad)} violating USB items, {len(gaps)} USB gaps", flush=True)
        if not gaps and not bad:
            return
        netid = {n: k + 1 for k, n in enumerate(names)}
        tw = maze.TRACK_W
        maze.TRACK_W = W
        try:
            g = maze.build(board, netid)
        finally:
            maze.TRACK_W = tw
        items, fails, retry = [], 0, []
        for net, it in gaps:
            nid = netid[net]
            a, _, ex_a = maze.ends_of(g, board, it[0], nid)
            b, _, ex_b = maze.ends_of(g, board, it[1], nid)
            path = maze.astar(g, nid, a, b) if a and b else None
            if path:
                maze.commit_path(g, board, net, nid, path, items, False, exact=(ex_a, ex_b))
            else:
                retry.append((net, it))
        if retry:   # neck down to 0.127 mm for joins that only fail at full width (fine-pitch pins)
            maze.add_to_board(board, items)
            items = []
            tw = maze.TRACK_W
            maze.TRACK_W = maze.FINE_W
            try:
                g = maze.build(board, netid)
            finally:
                maze.TRACK_W = tw
            for net, it in retry:
                nid = netid[net]
                a, _, ex_a = maze.ends_of(g, board, it[0], nid)
                b, _, ex_b = maze.ends_of(g, board, it[1], nid)
                path = maze.astar(g, nid, a, b) if a and b else None
                if path:
                    maze.commit_path(g, board, net, nid, path, items, False, exact=(ex_a, ex_b), width=maze.FINE_W)
                    print(f"   {net}: joined with 0.127 mm neck-down", flush=True)
                else:
                    fails += 1
        maze.add_to_board(board, items)
        print(f"   re-joined {len(gaps) - fails}, failed {fails}", flush=True)


if __name__ == "__main__":
    main()
