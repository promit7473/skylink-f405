"""Plane fan-out for Rev C (8-layer):
Every SMD pad on a plane net (GND -> In1/In3/In6, +5V / +3V8_LTE / +3V3 / +3V3_SOC -> In4)
gets a via right next to it (or via-in-pad on thermal pads) plus a short stub, clearance-checked
against all other copper.

Usage:
  PYTHONPATH=/usr/lib/python3/dist-packages /usr/bin/python3 fanout.py [check|apply]
"""
import json
import math
import os
import shutil
import subprocess
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD = os.path.join(HERE, "..", "stm32_fc_revc.kicad_pcb")
OUT_DIR = os.path.join(HERE, "route")
OUT = os.path.join(OUT_DIR, "fanout.json")

sys.path.insert(0, HERE)
from board_cfg import X0, Y0, X1, Y1  # noqa: E402
from zones import POLY_3V8, POLY_3V3, POLY_3V3_SOC  # noqa: E402

PLANE_NETS = {"GND", "+5V", "+3V8_LTE", "+3V3", "+3V3_SOC"}
ISLANDS = {
    "+3V8_LTE": POLY_3V8,
    "+3V3": POLY_3V3,
    "+3V3_SOC": POLY_3V3_SOC,
}
REGION_MARGIN = 0.55  # via radius + zone clearance margin inside its own island
EDGE = 0.6
ANTENNA = (X0, 90.6, X0 + 6.1, 105.4)
mm = pcbnew.ToMM


def in_poly(x, y, poly):
    inside = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def dist_to_poly_edge(x, y, poly):
    best = 1e9
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        dx, dy = x2 - x1, y2 - y1
        tt = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(x - (x1 + tt * dx), y - (y1 + tt * dy)))
    return best


def region_ok(net, x, y):
    if net == "GND":
        return True
    if net in ISLANDS:
        poly = ISLANDS[net]
        return in_poly(x, y, poly) and dist_to_poly_edge(x, y, poly) >= REGION_MARGIN
    if net == "+5V":
        for poly in ISLANDS.values():
            if in_poly(x, y, poly) or dist_to_poly_edge(x, y, poly) < REGION_MARGIN:
                return False
        return True
    return False


def rect_of(p, grow=0.0):
    bb = p.GetBoundingBox()
    return (mm(bb.GetX()) - grow, mm(bb.GetY()) - grow, mm(bb.GetRight()) + grow, mm(bb.GetBottom()) + grow)


def pt_rect_dist(px, py, r):
    dx = max(r[0] - px, 0, px - r[2])
    dy = max(r[1] - py, 0, py - r[3])
    return math.hypot(dx, dy)


def seg_rect_dist(ax, ay, bx, by, r, steps=12):
    return min(pt_rect_dist(ax + (bx - ax) * i / steps, ay + (by - ay) * i / steps, r) for i in range(steps + 1))


def main(apply_to_main=False):
    os.makedirs(OUT_DIR, exist_ok=True)
    b = pcbnew.LoadBoard(BOARD)
    # Remove any previous fanout tracks/vias (keep handroute tracks/vias)
    hand = json.load(open(os.path.join(OUT_DIR, "handroute.json"))) if os.path.exists(os.path.join(OUT_DIR, "handroute.json")) else {"tracks": [], "vias": []}
    for t in list(b.GetTracks()):
        b.Remove(t)
    from handroute import add_to_board as add_hand
    add_hand(b, hand["tracks"], hand["vias"])

    pads = []
    for f in b.GetFootprints():
        ref = f.GetReference()
        for p in f.Pads():
            on_f, on_b = p.IsOnLayer(pcbnew.F_Cu), p.IsOnLayer(pcbnew.B_Cu)
            th = p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
            pads.append({
                "pad": p, "fp": f, "ref": ref, "net": p.GetNetname(),
                "r": rect_of(p), "F": on_f or th, "B": on_b or th, "th": th,
            })

    keepouts = []
    for f in b.GetFootprints():
        for z in f.Zones():
            if z.GetIsRuleArea():
                r = z.GetBoundingBox()
                keepouts.append(((mm(r.GetX()), mm(r.GetY()), mm(r.GetRight()), mm(r.GetBottom())),
                                 z.GetDoNotAllowVias(), z.GetDoNotAllowTracks(),
                                 {b.GetLayerName(l) for l in z.GetLayerSet().Seq()}))

    tracks = []
    for tr in b.GetTracks():
        if tr.GetClass() == "PCB_VIA":
            continue
        tracks.append((mm(tr.GetStart().x), mm(tr.GetStart().y), mm(tr.GetEnd().x), mm(tr.GetEnd().y),
                       b.GetLayerName(tr.GetLayer()), tr.GetNetname(), mm(tr.GetWidth()) / 2))
    vias = [(mm(v.GetPosition().x), mm(v.GetPosition().y), v.GetNetname(), mm(v.GetWidth(pcbnew.F_Cu)) / 2)
            for v in b.GetTracks() if v.GetClass() == "PCB_VIA"]
    stubs = []
    out = []

    rings = []
    for ic, w in (("U10", 1.5), ("U40", 1.3), ("U42", 0.9), ("U32", 1.0)):
        f = b.FindFootprintByReference(ic)
        bbs = [p.GetBoundingBox() for p in f.Pads()]
        rings.append((ic, (min(mm(q.GetX()) for q in bbs) - w, min(mm(q.GetY()) for q in bbs) - w,
                           max(mm(q.GetRight()) for q in bbs) + w, max(mm(q.GetBottom()) for q in bbs) + w)))

    POWER_CLASS = {"VBAT", "+5V", "+3V8_LTE", "BUCK_SW", "LTE_SW"}
    SUPPLY_3V3 = {"+3V3", "+3V3_SENS", "VDDA", "+3V3_SOC"}

    def pair_clr(n1, n2, r1="", r2=""):
        if n1 in POWER_CLASS or n2 in POWER_CLASS:
            return 0.21
        if r1 == "U40" or r2 == "U40":
            return 0.105
        if n1 in SUPPLY_3V3 or n2 in SUPPLY_3V3:
            return 0.155
        return 0.135

    # Skip U32 antenna overhang mechanical pads (36..48, 50, 53) which sit inside the antenna rule area
    U32_SKIP = {str(k) for k in range(36, 49)} | {"50", "53"}
    todo = [d for d in pads if d["net"] in PLANE_NETS and not d["th"]
            and not (d["ref"] == "U32" and d["pad"].GetNumber() in U32_SKIP)]
    # Deduplicate multi-pad thermal arrays (U32.49) to a single center pad entry per coordinate
    seen_pos = set()
    dedup_todo = []
    for d in todo:
        key = (d["ref"], d["pad"].GetNumber(), round(mm(d["pad"].GetPosition().x), 2), round(mm(d["pad"].GetPosition().y), 2))
        if key not in seen_pos:
            seen_pos.add(key)
            dedup_todo.append(d)
    todo = dedup_todo
    fails = []

    for d in todo:
        p, f, ref, net = d["pad"], d["fp"], d["ref"], d["net"]
        layer = "F.Cu" if d["F"] else "B.Cu"
        cx, cy = mm(p.GetPosition().x), mm(p.GetPosition().y)
        w, h = d["r"][2] - d["r"][0], d["r"][3] - d["r"][1]
        fine = ref in ("U40", "U44", "U45", "U21", "U23", "U51") or ref.startswith("C11") or ref.startswith("C12") or ref.startswith("C13")
        via_d = 0.45 if fine else 0.50
        via_drill = 0.20 if fine else 0.25
        stub_w = 0.16 if fine else 0.25

        def seg_dist(px, py, ax, ay, bx2, by2):
            dx, dy = bx2 - ax, by2 - ay
            L = dx * dx + dy * dy
            tt = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
            return math.hypot(px - (ax + tt * dx), py - (ay + tt * dy))

        def via_ok(x, y):
            if x < X0 + EDGE or x > X1 - EDGE or y < Y0 + EDGE or y > Y1 - EDGE:
                return False
            if not region_ok(net, x, y):
                return False
            for ic, r in rings:
                if ref != ic and r[0] <= x <= r[2] and r[1] <= y <= r[3] and not f.IsFlipped():
                    return False
            for ax, ay, bx2, by2, tl, tn, hw in tracks:
                if tn != net and seg_dist(x, y, ax, ay, bx2, by2) < via_d / 2 + hw + pair_clr(net, tn, ref):
                    return False
            for r, nv, nt, lays in keepouts:
                if nv and pt_rect_dist(x, y, r) < via_d / 2 + 0.05:
                    return False
            for o in pads:
                if o["net"] == net and not o["th"]:
                    continue
                need_clr = 0.25 if o["th"] else pair_clr(net, o["net"], ref, o["ref"])
                if pt_rect_dist(x, y, o["r"]) < via_d / 2 + need_clr:
                    return False
            for vx, vy, vn, vr in vias:
                need_clr = 0.05 if vn == net else pair_clr(net, vn, ref) + 0.03
                if math.hypot(vx - x, vy - y) < via_d / 2 + vr + need_clr:
                    return False
            for ax, ay, bx2, by2, sl, sn, sw in stubs:
                if sn != net and seg_dist(x, y, ax, ay, bx2, by2) < via_d / 2 + sw / 2 + pair_clr(net, sn, ref):
                    return False
            return True

        def stub_ok(x, y):
            for ax, ay, bx2, by2, tl, tn, hw in tracks:
                if tn != net and tl == layer:
                    c_need = stub_w / 2 + hw + pair_clr(net, tn, ref)
                    for px, py in ((ax, ay), (bx2, by2)):
                        if seg_rect_dist(cx, cy, x, y, (px, py, px, py), 24) < c_need:
                            return False
                    for k2 in range(1, 12):
                        px, py = ax + (bx2 - ax) * k2 / 12, ay + (by2 - ay) * k2 / 12
                        if seg_rect_dist(cx, cy, x, y, (px, py, px, py), 24) < c_need:
                            return False
            for r, nv, nt, lays in keepouts:
                if nt and layer in lays and seg_rect_dist(cx, cy, x, y, r, 24) < stub_w / 2 + 0.05:
                    return False
            for o in pads:
                if o["net"] == net or not o[layer[0]]:
                    continue
                if seg_rect_dist(cx, cy, x, y, o["r"]) < stub_w / 2 + pair_clr(net, o["net"], ref, o["ref"]):
                    return False
            for vx, vy, vn, vr in vias:
                if vn != net and seg_rect_dist(cx, cy, x, y, (vx, vy, vx, vy)) < stub_w / 2 + vr + pair_clr(net, vn, ref):
                    return False
            for ax, ay, bx2, by2, sl, sn, sw in stubs:
                if sn != net and sl == layer:
                    if min(seg_rect_dist(cx, cy, x, y, (ax, ay, ax, ay)),
                           seg_rect_dist(cx, cy, x, y, (bx2, by2, bx2, by2))) < (stub_w + sw) / 2 + pair_clr(net, sn, ref):
                        return False
            return True

        placed = None
        if min(w, h) >= 1.2 and region_ok(net, cx, cy):
            pts_grid = [(round((cx + ix * 0.35) / 0.05) * 0.05, round((cy + iy * 0.35) / 0.05) * 0.05)
                        for ix in range(-6, 7) for iy in range(-6, 7)]
            pts_grid.sort(key=lambda pt: math.hypot(pt[0] - cx, pt[1] - cy))
            for tx, ty in pts_grid:
                if d["r"][0] + via_d / 2 <= tx <= d["r"][2] - via_d / 2 and d["r"][1] + via_d / 2 <= ty <= d["r"][3] - via_d / 2:
                    if via_ok(tx, ty):
                        placed = (tx, ty)
                        break
        if not placed:
            fc = f.GetPosition()
            if ref == "U40":
                # QFN-128 0.35mm pitch: exit strictly perpendicular to the package side so stubs never clip adjacent pads
                dx_c, dy_c = cx - mm(fc.x), cy - mm(fc.y)
                base = math.atan2(round(dy_c / 3.0), round(dx_c / 3.0))
                angles = (0,)
            else:
                base = math.atan2(cy - mm(fc.y), cx - mm(fc.x)) if (abs(cx - mm(fc.x)) + abs(cy - mm(fc.y))) > 0.05 else 0
                angles = (0, 30, -30, 60, -60, 90, -90, 120, -120, 150, -150, 180)
            for extra in (0.0, 0.15, 0.3, 0.5, 0.75, 1.05, 1.4, 1.8, 2.3):
                for da in angles:
                    a = base + math.radians(da)
                    ux, uy = math.cos(a), math.sin(a)
                    reach = abs(ux) * w / 2 + abs(uy) * h / 2
                    dist = reach + via_d / 2 + 0.10 + extra
                    x, y = round((cx + ux * dist) / 0.025) * 0.025, round((cy + uy * dist) / 0.025) * 0.025
                    if via_ok(x, y) and stub_ok(x, y):
                        placed = (x, y)
                        break
                if placed:
                    break
        if not placed:
            fails.append(f"{ref}.{p.GetNumber()} ({net}) at ({cx:.2f},{cy:.2f})")
            continue
        x, y = placed
        vias.append((x, y, net, via_d / 2))
        item = {"net": net, "via": [x, y], "d": via_d, "drill": via_drill}
        if math.hypot(x - cx, y - cy) > 0.05 and not (d["r"][0] <= x <= d["r"][2] and d["r"][1] <= y <= d["r"][3]):
            stubs.append((cx, cy, x, y, layer, net, stub_w))
            item["stub"] = {"layer": layer, "a": [cx, cy], "b": [x, y], "w": stub_w}
        out.append(item)

    json.dump(out, open(OUT, "w"), indent=0)
    print(f"fan-out: {len(out)} of {len(todo)} plane pads; {len(fails)} could not be fanned out")
    for s in fails:
        print("  -", s)

    # Apply to board and run DRC check
    MM = pcbnew.FromMM
    for item in out:
        vv = pcbnew.PCB_VIA(b)
        vv.SetPosition(pcbnew.VECTOR2I(MM(item["via"][0]), MM(item["via"][1])))
        vv.SetWidth(MM(item["d"]))
        vv.SetDrill(MM(item["drill"]))
        vv.SetNet(b.FindNet(item["net"]))
        vv.SetLocked(True)
        b.Add(vv)
        if "stub" in item:
            s = item["stub"]
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(MM(s["a"][0]), MM(s["a"][1])))
            t.SetEnd(pcbnew.VECTOR2I(MM(s["b"][0]), MM(s["b"][1])))
            t.SetWidth(MM(s["w"]))
            t.SetLayer(pcbnew.F_Cu if s["layer"] == "F.Cu" else pcbnew.B_Cu)
            t.SetNet(b.FindNet(item["net"]))
            t.SetLocked(True)
            b.Add(t)

    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    path = BOARD if apply_to_main else os.path.join(OUT_DIR, "fanout_check.kicad_pcb")
    b.Save(path)
    if not apply_to_main:
        shutil.copy(os.path.join(HERE, "..", "stm32_fc_revc.kicad_pro"), path[:-4] + "pro")
        dru = os.path.join(HERE, "..", "stm32_fc_revc.kicad_dru")
        if os.path.exists(dru):
            shutil.copy(dru, path[:-4] + "dru")
    rep = os.path.join(OUT_DIR, "fanout_check.json")
    subprocess.run(["kicad-cli", "pcb", "drc", "--format", "json", "--severity-error", "-o", rep, path], capture_output=True)
    d = json.load(open(rep))
    print(f"fanout DRC: {len(d['violations'])} violations, {len(d['unconnected_items'])} unconnected")
    for x in d["violations"][:15]:
        print("  ", x["type"], "|", " / ".join(i["description"][:65] for i in x["items"]),
              [(round(i["pos"]["x"], 2), round(i["pos"]["y"], 2)) for i in x["items"]][:1])


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    main(apply_to_main=(mode == "apply"))
