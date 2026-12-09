"""Rev C trace beautifier: merge collinear segments and replace staircase chains by clean 45-degree paths.

  python beautify.py <in.kicad_pcb> <out.kicad_pcb> [rounds=3]
Locked tracks (tuned High-Speed USB pairs, hand-placed copper) are never touched.
Per (net, layer), track chains are cut at anchors (pads, vias, branch points, width changes, locked copper).
1. merge: consecutive collinear segments of a chain become one segment (identical geometry);
2. smooth: a chain of >= 3 segments is replaced by a 2-segment octilinear path (straight + 45 deg, both bend orders
   tried) when it is shorter and clear of other-net copper (tracks on the layer, all vias, pads on the layer) by the
   larger of the two nets' clearance + 0.02 mm;
3. verify: kicad-cli DRC; every new track named in an error is reverted to its original chain; repeat until clean.
The .kicad_pro/.kicad_dru next to <in> are copied next to the work files.
Run with KiCad's python:  PYTHONPATH=/usr/lib/python3/dist-packages /usr/bin/python3 beautify.py ...
"""
import json
import math
import os
import shutil
import subprocess
import sys
from collections import defaultdict

import pcbnew

MM = pcbnew.FromMM
POWER = ("+", "VBAT", "VBUS", "VDD")


def clr(net):
    return 0.20 if net.startswith(POWER) else 0.10


def key(p):
    return (round(p.x / 1000), round(p.y / 1000))   # 1 um


def dseg(px, py, ax, ay, bx, by):
    L2 = (bx - ax) ** 2 + (by - ay) ** 2 or 1e-12
    u = max(0, min(1, ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / L2))
    return math.hypot(px - ax - u * (bx - ax), py - ay - u * (by - ay))


def segseg(a, b, c, d):
    def cr(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    if cr(a, b, c) * cr(a, b, d) < 0 and cr(c, d, a) * cr(c, d, b) < 0:
        return 0.0
    return min(dseg(*a, *c, *d), dseg(*b, *c, *d), dseg(*c, *a, *b), dseg(*d, *a, *b))


def octi(a, b):
    """the two 2-segment octilinear paths a -> k -> b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    ax_, ay_ = abs(dx), abs(dy)
    sx, sy = math.copysign(1, dx), math.copysign(1, dy)
    if ax_ >= ay_:
        k1 = (a[0] + sx * (ax_ - ay_), a[1])          # straight first, then 45
        k2 = (a[0] + sx * ay_, a[1] + sy * ay_)        # 45 first, then straight
    else:
        k1 = (a[0], a[1] + sy * (ay_ - ax_))
        k2 = (a[0] + sx * ax_, a[1] + sy * ax_)
    return [[a, k1, b], [a, k2, b]]


class Board:
    def __init__(self, path):
        self.b = pcbnew.LoadBoard(path)

    def obstacles(self):
        """per layer: list of (net, kind, geom, half-width) in mm, plus a coarse grid index."""
        obs = defaultdict(list)
        for t in self.b.GetTracks():
            if t.Type() == pcbnew.PCB_VIA_T:
                p = t.GetPosition()
                g = ((p.x / 1e6, p.y / 1e6), (p.x / 1e6, p.y / 1e6))
                for lay in (pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In2_Cu, pcbnew.In5_Cu, self.b.GetLayerID("In3.Cu"),
                            self.b.GetLayerID("In6.Cu"), self.b.GetLayerID("In1.Cu"), self.b.GetLayerID("In4.Cu")):
                    obs[lay].append((t.GetNetname(), g, t.GetWidth(pcbnew.F_Cu) / 2e6, t))
            else:
                s, e = t.GetStart(), t.GetEnd()
                obs[t.GetLayer()].append((t.GetNetname(), ((s.x / 1e6, s.y / 1e6), (e.x / 1e6, e.y / 1e6)),
                                          t.GetWidth() / 2e6, t))
        pads = defaultdict(list)
        for f in self.b.GetFootprints():
            for p in f.Pads():
                bb = p.GetBoundingBox()
                for lay in p.GetLayerSet().Seq():
                    pads[lay].append((p.GetNetname(), (bb.GetX() / 1e6, bb.GetY() / 1e6, bb.GetRight() / 1e6,
                                                       bb.GetBottom() / 1e6)))
        return obs, pads


def chains(board):
    """unlocked track chains per (net, layer) between anchors."""
    tracks = [t for t in board.b.GetTracks() if t.Type() != pcbnew.PCB_VIA_T]
    deg = defaultdict(list)
    for t in tracks:
        for e in (t.GetStart(), t.GetEnd()):
            deg[(t.GetNetname(), t.GetLayer(), key(e))].append(t)
    anchor = set()
    for t in board.b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            for lay in range(pcbnew.PCB_LAYER_ID_COUNT):
                anchor.add((t.GetNetname(), lay, key(t.GetPosition())))
    padpts = []
    for f in board.b.GetFootprints():
        for p in f.Pads():
            padpts.append((p.GetNetname(), p))
    padnets = defaultdict(list)
    for n, p in padpts:
        padnets[n].append(p)
    def is_anchor(k, ts):
        net, lay, pt = k
        if len(ts) != 2 or k in anchor:
            return True
        if any(t.IsLocked() for t in ts) or ts[0].GetWidth() != ts[1].GetWidth():
            return True
        v = pcbnew.VECTOR2I(pt[0] * 1000, pt[1] * 1000)
        return any(p.IsOnLayer(lay) and p.HitTest(v) for p in padnets.get(net, ()))
    seen = set()
    out = []
    for t in tracks:
        if t.IsLocked() or id(t) in seen:
            continue
        # walk to one end of the chain
        net, lay = t.GetNetname(), t.GetLayer()
        chain = [t]
        seen.add(id(t))
        for direction in (0, 1):
            cur = t
            end = cur.GetEnd() if direction == 0 else cur.GetStart()
            while True:
                k = (net, lay, key(end))
                ts = deg[k]
                if is_anchor(k, ts):
                    break
                nxt = ts[0] if ts[1] is cur else ts[1]
                if id(nxt) in seen or nxt.IsLocked():
                    break
                seen.add(id(nxt))
                if direction == 0:
                    chain.append(nxt)
                else:
                    chain.insert(0, nxt)
                end = nxt.GetEnd() if key(nxt.GetStart()) == key(end) else nxt.GetStart()
                cur = nxt
        out.append(chain)
    return out


def ordered_points(chain):
    if len(chain) == 1:
        s, e = chain[0].GetStart(), chain[0].GetEnd()
        return [(s.x / 1e6, s.y / 1e6), (e.x / 1e6, e.y / 1e6)]
    a, b = chain[0], chain[1]
    shared = {key(a.GetStart()), key(a.GetEnd())} & {key(b.GetStart()), key(b.GetEnd())}
    first = a.GetStart() if key(a.GetEnd()) in shared else a.GetEnd()
    pts = [first]
    cur = first
    for t in chain:
        nxt = t.GetEnd() if key(t.GetStart()) == key(cur) else t.GetStart()
        pts.append(nxt)
        cur = nxt
    return [(p.x / 1e6, p.y / 1e6) for p in pts]


def clear(path, net, layer, half, obs, pads, skip):
    c0 = clr(net)
    for a, b in zip(path, path[1:]):
        x0, x1 = min(a[0], b[0]) - 1.5, max(a[0], b[0]) + 1.5
        y0, y1 = min(a[1], b[1]) - 1.5, max(a[1], b[1]) + 1.5
        for n, (p, q), h, t in obs[layer]:
            if n == net or id(t) in skip:
                continue
            if max(p[0], q[0]) < x0 or min(p[0], q[0]) > x1 or max(p[1], q[1]) < y0 or min(p[1], q[1]) > y1:
                continue
            if segseg(a, b, p, q) - h - half < max(c0, clr(n)) + 0.02:
                return False
        for n, (bx0, by0, bx1, by1) in pads[layer]:
            if n == net or bx1 < x0 or bx0 > x1 or by1 < y0 or by0 > y1:
                continue
            for i in range(31):
                px, py = a[0] + (b[0] - a[0]) * i / 30, a[1] + (b[1] - a[1]) * i / 30
                if math.hypot(max(bx0 - px, 0, px - bx1), max(by0 - py, 0, py - by1)) - half < max(c0, clr(n)) + 0.02:
                    return False
    return True


def plength(pts):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


def collinear(a, b, c):
    return abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) < 1e-4


def rewrite(board, chain, pts):
    t0 = chain[0]
    net, lay, w = t0.GetNet(), t0.GetLayer(), t0.GetWidth()
    new = []
    for a, b in zip(pts, pts[1:]):
        if math.hypot(b[0] - a[0], b[1] - a[1]) < 1e-4:
            continue
        t = pcbnew.PCB_TRACK(board.b)
        t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
        t.SetEnd(pcbnew.VECTOR2I(MM(b[0]), MM(b[1])))
        t.SetWidth(w)
        t.SetLayer(lay)
        t.SetNet(net)
        board.b.Add(t)
        new.append(t)
    old = [(t.GetStart(), t.GetEnd()) for t in chain]
    for t in chain:
        board.b.Remove(t)
    return new, old


def drc(board, path):
    pcbnew.ZONE_FILLER(board.b).Fill(board.b.Zones())
    board.b.Save(path)
    rep = path + ".json"
    subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "-o", rep, path], capture_output=True)
    d = json.load(open(rep))
    bad = set()
    for v in d["violations"]:
        if v["severity"] == "error":
            for i in v["items"]:
                bad.add(i.get("uuid"))
    return len(d["unconnected_items"]), sum(v["severity"] == "error" for v in d["violations"]), bad


def main():
    src, out = sys.argv[1], sys.argv[2]
    rounds = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    work = os.path.splitext(out)[0] + "_work.kicad_pcb"
    for ext in (".kicad_pro", ".kicad_dru"):
        for dst in (work, out):
            shutil.copy(os.path.splitext(src)[0] + ext, os.path.splitext(dst)[0] + ext)
    board = Board(src)
    o0, e0, _ = drc(board, work)
    print(f"start: {o0} open, {e0} errors")
    for rnd in range(rounds):
        obs, pads = board.obstacles()
        merged = smoothed = 0
        changes = []          # (new tracks, chain-old geometry, net, layer, width)
        for chain in chains(board):
            pts = ordered_points(chain)
            # 1) merge collinear interior points
            m = [pts[0]]
            for i in range(1, len(pts) - 1):
                if not collinear(m[-1], pts[i], pts[i + 1]):
                    m.append(pts[i])
            m.append(pts[-1])
            target = m
            # 2) smooth a staircase into an octilinear 2-segment path
            if len(chain) >= 3:
                net, lay, half = chain[0].GetNetname(), chain[0].GetLayer(), chain[0].GetWidth() / 2e6
                skip = {id(t) for t in chain}
                for cand in octi(pts[0], pts[-1]):
                    if plength(cand) < plength(pts) - 0.05 and len(cand) < len(m) and \
                            clear(cand, net, lay, half, obs, pads, skip):
                        target = cand
                        smoothed += 1
                        break
            if len(target) < len(pts):
                if target is m:
                    merged += 1
                info = (chain[0].GetNet(), chain[0].GetLayer(), chain[0].GetWidth(), pts)
                new, _ = rewrite(board, chain, target)
                changes.append((new, info))
        o, e, bad = drc(board, work)
        print(f"round {rnd}: merged {merged} chains, smoothed {smoothed}; DRC {o} open, {e} errors", flush=True)
        # revert changes involved in new errors (or all if connectivity got worse)
        for attempt in range(4):
            if o <= o0 and e <= e0:
                break
            reverted = 0
            for new, (net, lay, w, pts) in changes:
                if not new or new[0].GetParent() is None:
                    continue
                if o > o0 or any(t.m_Uuid.AsString() in bad for t in new):
                    for t in new:
                        board.b.Remove(t)
                    for a, b in zip(pts, pts[1:]):
                        t = pcbnew.PCB_TRACK(board.b)
                        t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
                        t.SetEnd(pcbnew.VECTOR2I(MM(b[0]), MM(b[1])))
                        t.SetWidth(w)
                        t.SetLayer(lay)
                        t.SetNet(net)
                        board.b.Add(t)
                    new.clear()
                    reverted += 1
            o, e, bad = drc(board, work)
            print(f"   reverted {reverted}; DRC {o} open, {e} errors", flush=True)
        if o > o0 or e > e0:
            print("could not reach a clean state - aborting with the input board")
            shutil.copy(src, out)
            return
        if merged + smoothed == 0:
            break
    pcbnew.ZONE_FILLER(board.b).Fill(board.b.Zones())
    board.b.Save(out)
    o, e, _ = drc(board, out)
    print(f"done: {o} open, {e} errors -> {out}")


if __name__ == "__main__":
    main()
