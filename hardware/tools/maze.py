"""8-layer Grid Maze Router (A*) for Rev C:
Routes all remaining open connections on 4 signal layers (F.Cu, B.Cu, In2.Cu-SIG, In5.Cu-SIG)
plus through vias on a 0.05 mm grid.

Usage:
  PYTHONPATH=/usr/lib/python3/dist-packages /usr/bin/python3 maze.py <board.kicad_pcb> <out.json>
"""
import heapq
import json
import math
import os
import re
import shutil
import subprocess
import sys
from collections import Counter

import numpy as np
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fanout import PLANE_NETS, region_ok  # noqa: E402

mm, MM = pcbnew.ToMM, pcbnew.FromMM
G = 0.05
TRACK_W = 0.15
FINE_W = 0.127
USB_W = 0.18  # USB class width (~48 ohm, stackup_netclass.py)
CLR = 0.14
POWER_CLR = 0.21
VIA_D, VIA_DRILL = 0.45, 0.20
NODE_LIMIT = 900_000
VIA_COST = 36
EDGE_CLR = 0.35
HOLE_CLR = 0.27

POWER_NETS = {"VBAT", "+5V", "+3V8_LTE", "BUCK_SW", "LTE_SW", "COMP_5V"}
SKIP_NETS = {"VBAT", "BUCK_SW", "LTE_SW", "LOGIC_SW", "CPU_SW", "DDR_SW", "SOC_SW",
             "LTE_ANT_MAIN", "ANT_MAIN_C", "LTE_ANT_DIV", "ANT_DIV_C", "GNSS_RF_IN", "GNSS_ANT"}
CLASS_CLR = {
    n: 0.155 for n in (
        "USBC_DP", "USBC_DM", "STM_USB_DP", "STM_USB_DM", "RV_USB_DP", "RV_USB_DM", "RVH_USB_DP", "RVH_USB_DM",
        "HUB_UP_DP", "HUB_UP_DM", "LTE_USB_DP", "LTE_USB_DM", "CAM_USB_DP", "CAM_USB_DM",
        "ESP_USB_DP", "ESP_USB_DM", "+3V3", "+3V3_SENS", "VDDA", "+3V3_SOC",
        "VDD_CPU", "VDD_LOGIC", "VDDQ_DDR", "+1V8_SOC",
    )
}
for n in POWER_NETS:
    CLASS_CLR[n] = POWER_CLR
for n in [k for k in CLASS_CLR if "USB" in k]:
    CLASS_CLR[n] = 0.17   # USB class 0.15 mm + margin for the 0.05 mm grid

# MAZE_ONLY="NET1,NET2": route just these nets (e.g. USB legs before everything else)
ONLY = set(filter(None, os.environ.get("MAZE_ONLY", "").split(",")))
# MAZE_NORIP=1: never rip up other nets (finishing passes on an otherwise routed board)
NORIP = os.environ.get("MAZE_NORIP") == "1"
LAYERS = ("F.Cu", "B.Cu", "In2.Cu-SIG", "In5.Cu-SIG")
LAYER_IDS = (pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In2_Cu, pcbnew.In5_Cu)
LAYER_COST = (1.0, 1.0, 1.05, 1.05)
_LNAME = dict(zip(LAYER_IDS, LAYERS))


def lname(layer_id):
    """Board layer id -> this router's layer name. (pcbnew.LayerName() returns the canonical 'In2.Cu', not the board's
    'In2.Cu-SIG', which silently hid every inner-layer track and keepout from the clearance grid.)"""
    return _LNAME.get(layer_id, pcbnew.LayerName(layer_id))


class Grid:
    def __init__(self, board):
        bb = board.GetBoardEdgesBoundingBox()
        self.x0, self.y0 = mm(bb.GetX()), mm(bb.GetY())
        self.nx = int(mm(bb.GetWidth()) / G) + 1
        self.ny = int(mm(bb.GetHeight()) / G) + 1
        self.occ = {l: np.zeros((self.ny, self.nx), dtype=np.int32) for l in LAYERS}
        self.via_block = np.zeros((self.ny, self.nx), dtype=np.int32)

    def ij(self, x, y):
        return int(round((y - self.y0) / G)), int(round((x - self.x0) / G))

    def xy(self, i, j):
        return self.x0 + j * G, self.y0 + i * G

    def stamp_rect(self, arr, x0, y0, x1, y1, val):
        i0, j0 = self.ij(x0, y0)
        i1, j1 = self.ij(x1, y1)
        i0, j0 = max(i0, 0), max(j0, 0)
        i1, j1 = min(i1, self.ny - 1), min(j1, self.nx - 1)
        if i1 < i0 or j1 < j0:
            return
        sub = arr[i0:i1 + 1, j0:j1 + 1]
        sub[(sub != 0) & (sub != val)] = -1
        sub[sub == 0] = val

    def _apply(self, arr, i0, i1, j0, j1, mask, val):
        sub = arr[i0:i1, j0:j1]
        hit = mask & (sub != 0) & (sub != val)
        sub[hit] = -1
        sub[mask & (sub == 0)] = val

    def stamp_seg(self, arr, ax, ay, bx, by, r, val):
        x0, x1 = min(ax, bx) - r, max(ax, bx) + r
        y0, y1 = min(ay, by) - r, max(ay, by) + r
        i0, j0 = self.ij(x0, y0)
        i1, j1 = self.ij(x1, y1)
        i0, j0 = max(i0, 0), max(j0, 0)
        i1, j1 = min(i1 + 1, self.ny), min(j1 + 1, self.nx)
        if i1 <= i0 or j1 <= j0:
            return
        ys = self.y0 + np.arange(i0, i1) * G
        xs = self.x0 + np.arange(j0, j1) * G
        X, Y = np.meshgrid(xs, ys)
        dx, dy = bx - ax, by - ay
        L = dx * dx + dy * dy
        if L == 0:
            d2 = (X - ax) ** 2 + (Y - ay) ** 2
        else:
            tt = np.clip(((X - ax) * dx + (Y - ay) * dy) / L, 0, 1)
            d2 = (X - (ax + tt * dx)) ** 2 + (Y - (ay + tt * dy)) ** 2
        self._apply(arr, i0, i1, j0, j1, d2 <= r * r, val)

    def stamp_disc(self, arr, x, y, r, val):
        self.stamp_seg(arr, x, y, x, y, r, val)


def build(board, netid, ignore_unlocked=False):
    g = Grid(board)
    infl_t = TRACK_W / 2 + CLR
    for f in board.GetFootprints():
        ref = f.GetReference()
        for p in f.Pads():
            nid = netid.get(p.GetNetname(), -1) if p.GetNetname() else -1
            bb = p.GetBoundingBox()
            th = p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
            clr = POWER_CLR if p.GetNetname() in POWER_NETS else max(CLR, CLASS_CLR.get(p.GetNetname(), 0))
            if ref == "U40" and p.GetNumber() != "129":
                clr = 0.095
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                clr = max(clr, HOLE_CLR)
            tw = FINE_W if ref == "U40" else TRACK_W
            for l, lid in zip(LAYERS, LAYER_IDS):
                if th or (lid in (pcbnew.F_Cu, pcbnew.B_Cu) and p.IsOnLayer(lid)):
                    infl = tw / 2 + clr
                    g.stamp_rect(g.occ[l], mm(bb.GetX()) - infl, mm(bb.GetY()) - infl,
                                 mm(bb.GetRight()) + infl, mm(bb.GetBottom()) + infl, nid)
            vinfl = VIA_D / 2 + clr + (0.08 if th else 0)
            if th or p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.B_Cu):
                g.stamp_rect(g.via_block, mm(bb.GetX()) - vinfl, mm(bb.GetY()) - vinfl,
                             mm(bb.GetRight()) + vinfl, mm(bb.GetBottom()) + vinfl, nid)
    for t in board.GetTracks():
        if ignore_unlocked and not t.IsLocked():
            continue
        nid = netid.get(t.GetNetname(), -1)
        clr = POWER_CLR if t.GetNetname() in POWER_NETS else max(CLR, CLASS_CLR.get(t.GetNetname(), 0))
        if t.GetClass() == "PCB_VIA":
            x, y = mm(t.GetPosition().x), mm(t.GetPosition().y)
            vw = mm(t.GetWidth(pcbnew.F_Cu))
            for l in LAYERS:
                g.stamp_disc(g.occ[l], x, y, vw / 2 + TRACK_W / 2 + clr, nid)
            g.stamp_disc(g.via_block, x, y, vw / 2 + VIA_D / 2 + clr, nid)
        else:
            l = lname(t.GetLayer())
            if l in LAYERS:
                r = mm(t.GetWidth()) / 2
                g.stamp_seg(g.occ[l], mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y),
                            r + TRACK_W / 2 + clr, nid)
                g.stamp_seg(g.via_block, mm(t.GetStart().x), mm(t.GetStart().y), mm(t.GetEnd().x), mm(t.GetEnd().y),
                            r + VIA_D / 2 + clr, nid)
    for f in board.GetFootprints():
        for z in f.Zones():
            if not z.GetIsRuleArea():
                continue
            r = z.GetBoundingBox()
            box = (mm(r.GetX()), mm(r.GetY()), mm(r.GetRight()), mm(r.GetBottom()))
            lays = {lname(l) for l in z.GetLayerSet().Seq()}
            for l in LAYERS:
                if z.GetDoNotAllowTracks() and l in lays:
                    g.stamp_rect(g.occ[l], box[0] - infl_t, box[1] - infl_t, box[2] + infl_t, box[3] + infl_t, -1)
            if z.GetDoNotAllowVias():
                g.stamp_rect(g.via_block, box[0] - VIA_D / 2, box[1] - VIA_D / 2, box[2] + VIA_D / 2, box[3] + VIA_D / 2, -1)
    e = int(math.ceil((EDGE_CLR + TRACK_W / 2) / G))
    ev = int(math.ceil((EDGE_CLR + VIA_D / 2) / G))
    for l in LAYERS:
        arr = g.occ[l]
        arr[:e, :] = -1
        arr[-e:, :] = -1
        arr[:, :e] = -1
        arr[:, -e:] = -1
    g.via_block[:ev, :] = -1
    g.via_block[-ev:, :] = -1
    g.via_block[:, :ev] = -1
    g.via_block[:, -ev:] = -1
    k = int(round(2.0 / G)) + e
    for arr in (*[g.occ[l] for l in LAYERS], g.via_block):
        for i in range(k):
            for j in range(k - i):
                for (ii, jj) in ((i, j), (i, g.nx - 1 - j), (g.ny - 1 - i, j), (g.ny - 1 - i, g.nx - 1 - j)):
                    arr[ii, jj] = -1
    return g


def astar(g, nid, starts, goals, plane_ok=None):
    goalset = set(goals)
    gi = [gg[1] for gg in goals]
    gj = [gg[2] for gg in goals]

    def h(i, j):
        if not goals:
            return 0
        return min(abs(i - a) + abs(j - b) for a, b in zip(gi, gj))

    openq = []
    best = {}
    for s in starts:
        best[s] = 0
        heapq.heappush(openq, (h(s[1], s[2]), 0, s, None))
    came = {}
    occ = tuple(g.occ[l] for l in LAYERS)
    steps = ((0, 1, 1), (0, -1, 1), (1, 0, 1), (-1, 0, 1), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414))
    n_exp = 0
    while openq:
        f, cost, node, parent = heapq.heappop(openq)
        if node in came:
            continue
        came[node] = parent
        if node in goalset or (plane_ok and g.via_block[node[1], node[2]] in (0, nid)
                               and all(g.occ[l][node[1], node[2]] in (0, nid) for l in LAYERS)
                               and plane_ok(*g.xy(node[1], node[2]))):
            path = [node]
            while came[path[-1]] is not None:
                path.append(came[path[-1]])
            return path[::-1]
        n_exp += 1
        if n_exp > NODE_LIMIT:
            return None
        L, i, j = node
        for di, dj, c in steps:
            ni, nj = i + di, j + dj
            if 0 <= ni < g.ny and 0 <= nj < g.nx:
                v = occ[L][ni, nj]
                if v == 0 or v == nid:
                    nn = (L, ni, nj)
                    nc = cost + c * LAYER_COST[L]
                    if nc < best.get(nn, 1e18):
                        best[nn] = nc
                        heapq.heappush(openq, (nc + h(ni, nj), nc, nn, node))
        v = g.via_block[i, j]
        if (v == 0 or v == nid) and all(occ[k][i, j] in (0, nid) for k in range(len(LAYERS))):
            for L2 in range(len(LAYERS)):
                if L2 == L:
                    continue
                nn = (L2, i, j)
                nc = cost + VIA_COST
                if nc < best.get(nn, 1e18):
                    best[nn] = nc
                    heapq.heappush(openq, (nc + h(i, j), nc, nn, node))
    return None


def clear_line(g, L, nid, a, b):
    (i1, j1), (i2, j2) = a, b
    n = max(abs(i2 - i1), abs(j2 - j1)) * 2
    if n == 0:
        return True
    arr = g.occ[LAYERS[L]]
    for k in range(n + 1):
        i = int(round(i1 + (i2 - i1) * k / n))
        j = int(round(j1 + (j2 - j1) * k / n))
        if arr[i, j] not in (0, nid):
            return False
    return True


def smooth(g, L, nid, pts):
    out = [pts[0]]
    k = 0
    while k < len(pts) - 1:
        m = len(pts) - 1
        while m > k + 1 and not clear_line(g, L, nid, pts[k], pts[m]):
            m -= 1
        out.append(pts[m])
        k = m
    return out


def simplify(path):
    out, vias = [], []
    cur_l, pts = path[0][0], [path[0][1:]]
    for (L, i, j) in path[1:]:
        if L != cur_l:
            vias.append((i, j))
            out.append((cur_l, pts))
            cur_l, pts = L, [(i, j)]
            continue
        if len(pts) >= 2:
            (i1, j1), (i2, j2) = pts[-2], pts[-1]
            if (i2 - i1, j2 - j1) == (i - i2, j - j2):
                pts[-1] = (i, j)
                continue
        pts.append((i, j))
    out.append((cur_l, pts))
    return out, vias


def pad_cells(g, board, ref, num, nid):
    f = board.FindFootprintByReference(ref)
    res = []
    for p in f.Pads():
        if p.GetNumber() != num:
            continue
        bb = p.GetBoundingBox()
        x0, y0, x1, y1 = mm(bb.GetX()), mm(bb.GetY()), mm(bb.GetRight()), mm(bb.GetBottom())
        th = p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH
        i0, j0 = g.ij(x0 + 0.04, y0 + 0.04)
        i1, j1 = g.ij(x1 - 0.04, y1 - 0.04)
        l_choices = list(enumerate(LAYER_IDS)) if th else [(0, pcbnew.F_Cu), (1, pcbnew.B_Cu)]
        for L, lid in l_choices:
            if not (th or p.IsOnLayer(lid)):
                continue
            arr = g.occ[LAYERS[L]]
            for i in range(max(i0, 0), min(i1, g.ny - 1) + 1):
                for j in range(max(j0, 0), min(j1, g.nx - 1) + 1):
                    x, y = g.xy(i, j)
                    if arr[i, j] in (0, nid) and p.HitTest(pcbnew.VECTOR2I(MM(x), MM(y)), 0):
                        res.append((L, i, j))
            if not res:
                i, j = g.ij(mm(p.GetPosition().x), mm(p.GetPosition().y))
                arr[i, j] = nid
                res.append((L, i, j))
                # For fine-pitch pads, also open 1 step outward along the pad axis
                for di, dj in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    ni, nj = i + di, j + dj
                    if 0 <= ni < g.ny and 0 <= nj < g.nx:
                        nx, ny = g.xy(ni, nj)
                        if p.HitTest(pcbnew.VECTOR2I(MM(nx), MM(ny)), 0):
                            arr[ni, nj] = nid
                            res.append((L, ni, nj))
    return res


def item_cells(g, it, nid):
    x, y = it["pos"]["x"], it["pos"]["y"]
    i, j = g.ij(x, y)
    d = it["description"]
    if d.startswith("Via"):
        for L in range(len(LAYERS)):
            g.occ[LAYERS[L]][i, j] = nid
        return [(L, i, j) for L in range(len(LAYERS))]
    for L, name in enumerate(LAYERS):
        if (" on " + name) in d:
            g.occ[name][i, j] = nid
            return [(L, i, j)]
    g.occ[LAYERS[0]][i, j] = nid
    return [(0, i, j)]


def plane_checker(net):
    return lambda x, y: region_ok(net, x, y)


def drc_unconnected(board, path):
    board.Save(path)
    rep = path[:-4] + "_drc.json"
    subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "--severity-error", "-o", rep, path], capture_output=True)
    d = json.load(open(rep))
    return d["unconnected_items"], len(d["violations"]), d["violations"]


def ends_of(g, board, it, nid):
    m = re.search(r"Pad (\S+) .* of (\S+) on", it["description"])
    if m:
        return pad_cells(g, board, m.group(2), m.group(1), nid), True, (it["pos"]["x"], it["pos"]["y"])
    return item_cells(g, it, nid), False, (it["pos"]["x"], it["pos"]["y"])


def commit_path(g, board, net, nid, path, out_items, plane, exact=(None, None), width=None):
    runs, vias = simplify(path)
    first, last = path[0][1:], path[-1][1:]
    clr = POWER_CLR if net in POWER_NETS else max(CLR, CLASS_CLR.get(net, 0))
    w = width or (USB_W if "USB" in net else TRACK_W)
    for k, (L, pts) in enumerate(runs):
        pts = smooth(g, L, nid, pts) if len(pts) > 2 else pts
        lay = LAYERS[L]
        xy = [g.xy(i, j) for i, j in pts]
        if k == 0 and exact[0]:
            xy[0] = tuple(exact[0])
        if k == len(runs) - 1 and exact[1] and not plane:
            xy[-1] = tuple(exact[1])
        for a, b in zip(xy, xy[1:]):
            out_items.append({"net": net, "layer": lay, "w": w, "a": a, "b": b})
            g.stamp_seg(g.occ[lay], a[0], a[1], b[0], b[1], w / 2 + TRACK_W / 2 + clr, nid)
            g.stamp_seg(g.via_block, a[0], a[1], b[0], b[1], w / 2 + VIA_D / 2 + clr, nid)
    cells = list(vias)
    if plane:
        cells.append(path[-1][1:])
    for (i, j) in cells:
        x, y = g.xy(i, j)
        if exact[0] and (i, j) == first:
            x, y = exact[0]
        elif exact[1] and not plane and (i, j) == last:
            x, y = exact[1]
        out_items.append({"net": net, "via": [x, y], "d": VIA_D, "drill": VIA_DRILL})
        for l in LAYERS:
            g.stamp_disc(g.occ[l], x, y, VIA_D / 2 + TRACK_W / 2 + clr, nid)
        g.stamp_disc(g.via_block, x, y, VIA_D + clr, nid)


def add_to_board(board, items):
    lmap = dict(zip(LAYERS, LAYER_IDS))
    for a in items:
        if "via" in a:
            v = pcbnew.PCB_VIA(board)
            v.SetPosition(pcbnew.VECTOR2I(MM(a["via"][0]), MM(a["via"][1])))
            v.SetWidth(MM(a["d"]))
            v.SetDrill(MM(a["drill"]))
            v.SetNet(board.FindNet(a["net"]))
            board.Add(v)
        else:
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(pcbnew.VECTOR2I(MM(a["a"][0]), MM(a["a"][1])))
            t.SetEnd(pcbnew.VECTOR2I(MM(a["b"][0]), MM(a["b"][1])))
            t.SetWidth(MM(a["w"]))
            t.SetLayer(lmap[a["layer"]])
            t.SetNet(board.FindNet(a["net"]))
            board.Add(t)


def rip_candidates(board, net, path, g):
    pts = np.array([g.xy(i, j) for (_, i, j) in path])
    hits = set()
    for t in board.GetTracks():
        if t.IsLocked() or t.GetNetname() == net or t.GetNetname() in SKIP_NETS:
            continue
        if t.GetClass() == "PCB_VIA":
            c = np.array([mm(t.GetPosition().x), mm(t.GetPosition().y)])
            if np.min(np.hypot(*(pts - c).T)) < VIA_D / 2 + TRACK_W / 2 + CLR + 0.05:
                hits.add(t.GetNetname())
        else:
            a = np.array([mm(t.GetStart().x), mm(t.GetStart().y)])
            b = np.array([mm(t.GetEnd().x), mm(t.GetEnd().y)])
            d = b - a
            L = float(d @ d) or 1e-9
            tt = np.clip(((pts - a) @ d) / L, 0, 1)
            proj = a + tt[:, None] * d
            if np.min(np.hypot(*(pts - proj).T)) < mm(t.GetWidth()) / 2 + TRACK_W / 2 + CLR + 0.05:
                hits.add(t.GetNetname())
    return hits


def main():
    src, out = sys.argv[1], sys.argv[2]
    work = os.path.splitext(out)[0] + ".kicad_pcb"
    stem, wstem = os.path.splitext(src)[0], os.path.splitext(work)[0]
    shutil.copy(stem + ".kicad_pro", wstem + ".kicad_pro")
    dru = stem + ".kicad_dru"
    if os.path.exists(dru):
        shutil.copy(dru, wstem + ".kicad_dru")
    board = pcbnew.LoadBoard(src)
    nets = sorted({str(n) for n in board.GetNetsByName().keys() if str(n)})
    netid = {n: k + 1 for k, n in enumerate(nets)}
    ripped = Counter()
    for rnd in range(8):
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        unc, nviol, viols = drc_unconnected(board, work)
        todo = []
        for x in unc:
            it = x["items"]
            m = re.search(r"\[([^\]]+)\]", it[0]["description"])
            if m and m.group(1) not in SKIP_NETS and (not ONLY or m.group(1) in ONLY):
                todo.append((m.group(1), it))
        print(f"round {rnd}: {len(todo)} open (DRC errors {nviol})", flush=True)
        if not todo:
            break
        todo.sort(key=lambda p: math.hypot(p[1][0]["pos"]["x"] - p[1][1]["pos"]["x"],
                                           p[1][0]["pos"]["y"] - p[1][1]["pos"]["y"]))
        g = build(board, netid)
        new_items, failed = [], []
        for net, it in todo:
            nid = netid[net]
            plane = net in PLANE_NETS
            a, a_is_pad, ex_a = ends_of(g, board, it[0], nid)
            b, b_is_pad, ex_b = ends_of(g, board, it[1], nid)
            path = None
            used_plane = False
            if plane:
                start = a if a_is_pad else b
                ex_s = ex_a if a_is_pad else ex_b
                path = astar(g, nid, start, [], plane_ok=plane_checker(net))
                if path:
                    used_plane = True
                    commit_path(g, board, net, nid, path, new_items, True, exact=(ex_s, None))
            if not path:
                path = astar(g, nid, a, b)
                if path:
                    commit_path(g, board, net, nid, path, new_items, False, exact=(ex_a, ex_b))
                else:
                    failed.append((net, it))
        add_to_board(board, new_items)
        print(f"   routed {len(todo) - len(failed)}, failed {len(failed)}", flush=True)
        if not failed:
            continue
        if NORIP:   # keep existing copper: stop instead of ripping up other nets
            break
        gp = build(board, netid, ignore_unlocked=True)
        rip = set()
        for net, it in failed:
            nid = netid[net]
            a, _, _ = ends_of(gp, board, it[0], nid)
            b, _, _ = ends_of(gp, board, it[1], nid)
            path = astar(gp, nid, a, b)
            if path:
                for n in rip_candidates(board, net, path, gp):
                    if ripped[n] < 4:
                        rip.add(n)
        if not rip:
            break
        for n in rip:
            ripped[n] += 1
        gone = [t for t in board.GetTracks() if not t.IsLocked() and t.GetNetname() in rip]
        for t in gone:
            board.Remove(t)
        print(f"   ripped up {len(rip)} nets ({len(gone)} items): {sorted(rip)}", flush=True)

    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    unc, nviol, viols = drc_unconnected(board, work)
    routes = {}
    for t in board.GetTracks():
        if t.IsLocked():
            continue
        n = t.GetNetname()
        if t.GetClass() == "PCB_VIA":
            routes.setdefault(n, []).append({"via": [mm(t.GetPosition().x), mm(t.GetPosition().y)],
                                             "d": mm(t.GetWidth(pcbnew.F_Cu)), "drill": mm(t.GetDrill())})
        else:
            routes.setdefault(n, []).append({"layer": lname(t.GetLayer()),
                                             "a": [mm(t.GetStart().x), mm(t.GetStart().y)],
                                             "b": [mm(t.GetEnd().x), mm(t.GetEnd().y)], "w": mm(t.GetWidth())})
    json.dump(routes, open(out, "w"))
    print(f"final: {len(unc)} unconnected, {nviol} DRC errors -> {out}")
    for x in unc[:20]:
        print("  -", " <-> ".join(i["description"][:45] for i in x["items"]))
    for x in viols[:20]:
        print("  !", x["type"], "|", " / ".join(i["description"][:55] for i in x["items"]))


if __name__ == "__main__":
    main()
